/*
 *  Copyright (C) 2026 Team Kodi
 *  This file is part of Kodi - https://kodi.tv
 *
 *  SPDX-License-Identifier: GPL-2.0-or-later
 *  See LICENSES/README.md for more information.
 */

#include "StaticServer.h"

#include <arpa/inet.h>
#include <cctype>
#include <cerrno>
#include <cstring>
#include <fcntl.h>
#include <mutex>
#include <netinet/in.h>
#include <string>
#include <sys/socket.h>
#include <sys/stat.h>
#include <thread>
#include <unistd.h>

namespace kodi_vega
{
namespace
{

std::mutex g_mutex;
bool g_running = false;

const char* MimeType(const std::string& path)
{
  struct Entry
  {
    const char* ext;
    const char* type;
  };
  static const Entry types[] = {
      {".html", "text/html; charset=utf-8"},
      {".js", "application/javascript"},
      {".wasm", "application/wasm"},
      {".json", "application/json"},
      {".css", "text/css"},
      {".png", "image/png"},
      {".jpg", "image/jpeg"},
  };
  for (const auto& t : types)
  {
    const size_t n = std::strlen(t.ext);
    if (path.size() >= n && path.compare(path.size() - n, n, t.ext) == 0)
      return t.type;
  }
  return "application/octet-stream";
}

bool SendAll(int fd, const char* data, size_t len)
{
  while (len > 0)
  {
    const ssize_t n = send(fd, data, len, MSG_NOSIGNAL);
    if (n < 0 && errno == EINTR)
      continue;
    if (n <= 0)
      return false;
    data += n;
    len -= static_cast<size_t>(n);
  }
  return true;
}

void SendStatus(int fd, const char* status)
{
  const std::string response = std::string("HTTP/1.1 ") + status +
                               "\r\nContent-Length: 0\r\nConnection: close\r\n\r\n";
  SendAll(fd, response.data(), response.size());
}

// Decodes %XX escapes and drops the query. Returns false for paths that could
// leave the root.
bool DecodePath(const std::string& raw, std::string& out)
{
  out.clear();
  for (size_t i = 0; i < raw.size() && raw[i] != '?' && raw[i] != '#'; ++i)
  {
    if (raw[i] == '%')
    {
      if (i + 2 >= raw.size() || !std::isxdigit(static_cast<unsigned char>(raw[i + 1])) ||
          !std::isxdigit(static_cast<unsigned char>(raw[i + 2])))
        return false;
      out += static_cast<char>(std::stoi(raw.substr(i + 1, 2), nullptr, 16));
      i += 2;
    }
    else
      out += raw[i];
  }
  return !out.empty() && out[0] == '/' && out.find("..") == std::string::npos &&
         out.find('\0') == std::string::npos;
}

void HandleClient(int fd, std::string root)
{
  std::string request;
  char buf[4096];
  while (request.find("\r\n\r\n") == std::string::npos && request.size() < 16384)
  {
    const ssize_t n = recv(fd, buf, sizeof(buf), 0);
    if (n <= 0)
    {
      close(fd);
      return;
    }
    request.append(buf, static_cast<size_t>(n));
  }

  const size_t methodEnd = request.find(' ');
  const size_t pathEnd = request.find(' ', methodEnd + 1);
  if (methodEnd == std::string::npos || pathEnd == std::string::npos)
  {
    SendStatus(fd, "400 Bad Request");
    close(fd);
    return;
  }
  const std::string method = request.substr(0, methodEnd);
  if (method != "GET" && method != "HEAD")
  {
    SendStatus(fd, "405 Method Not Allowed");
    close(fd);
    return;
  }

  std::string path;
  if (!DecodePath(request.substr(methodEnd + 1, pathEnd - methodEnd - 1), path))
  {
    SendStatus(fd, "400 Bad Request");
    close(fd);
    return;
  }
  if (path.back() == '/')
    path += "index.html";

  const std::string file = root + path;
  const int in = open(file.c_str(), O_RDONLY);
  struct stat st;
  if (in < 0 || fstat(in, &st) != 0 || !S_ISREG(st.st_mode))
  {
    if (in >= 0)
      close(in);
    SendStatus(fd, "404 Not Found");
    close(fd);
    return;
  }

  const std::string header = std::string("HTTP/1.1 200 OK\r\n") +
                             "Content-Type: " + MimeType(path) + "\r\n" +
                             "Content-Length: " + std::to_string(st.st_size) + "\r\n" +
                             "Cross-Origin-Opener-Policy: same-origin\r\n"
                             "Cross-Origin-Embedder-Policy: require-corp\r\n"
                             "Cross-Origin-Resource-Policy: same-origin\r\n"
                             "Cache-Control: no-cache\r\n"
                             "Connection: close\r\n\r\n";
  bool ok = SendAll(fd, header.data(), header.size());

  if (method == "GET")
  {
    static constexpr size_t CHUNK = 256 * 1024;
    std::string chunk(CHUNK, '\0');
    while (ok)
    {
      const ssize_t n = read(in, chunk.data(), CHUNK);
      if (n < 0 && errno == EINTR)
        continue;
      if (n <= 0)
        break;
      ok = SendAll(fd, chunk.data(), static_cast<size_t>(n));
    }
  }

  close(in);
  close(fd);
}

} // namespace

std::string StartStaticServer(const std::string& root, int port)
{
  std::lock_guard<std::mutex> lock(g_mutex);
  if (g_running)
    return "";

  const int listener = socket(AF_INET, SOCK_STREAM | SOCK_CLOEXEC, 0);
  if (listener < 0)
    return std::string("socket: ") + std::strerror(errno);

  const int yes = 1;
  setsockopt(listener, SOL_SOCKET, SO_REUSEADDR, &yes, sizeof(yes));

  sockaddr_in addr{};
  addr.sin_family = AF_INET;
  addr.sin_port = htons(static_cast<uint16_t>(port));
  addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
  if (bind(listener, reinterpret_cast<sockaddr*>(&addr), sizeof(addr)) != 0 ||
      listen(listener, 16) != 0)
  {
    const std::string error = std::string("bind/listen: ") + std::strerror(errno);
    close(listener);
    return error;
  }

  std::thread(
      [listener, root]()
      {
        while (true)
        {
          const int fd = accept4(listener, nullptr, nullptr, SOCK_CLOEXEC);
          if (fd < 0)
          {
            if (errno == EINTR || errno == ECONNABORTED)
              continue;
            break;
          }
          std::thread(HandleClient, fd, root).detach();
        }
        close(listener);
        std::lock_guard<std::mutex> lock(g_mutex);
        g_running = false;
      })
      .detach();

  g_running = true;
  return "";
}

} // namespace kodi_vega
