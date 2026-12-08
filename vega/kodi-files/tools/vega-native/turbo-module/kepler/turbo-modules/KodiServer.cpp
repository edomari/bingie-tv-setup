#include "KodiServer.h"

#include <dlfcn.h>

#include <string>

namespace KodiServerTurboModule {

void KodiServer::keyAnchor() {}

void KodiServer::key(std::string name, bool down) {
  using KeyFn = void (*)(const char*, int);
  // libkodi sits next to this library and is loaded (RTLD_LOCAL) by the
  // KodiSurfaceView library; keys pressed before that are dropped.
  static KeyFn fn = nullptr;
  if (!fn) {
    Dl_info info{};
    dladdr(reinterpret_cast<void*>(&KodiServer::keyAnchor), &info);
    std::string path = info.dli_fname ? info.dli_fname : "";
    path = path.substr(0, path.rfind('/') + 1) + "libkodi.so";
    if (void* kodi = dlopen(path.c_str(), RTLD_NOW | RTLD_NOLOAD))
      fn = reinterpret_cast<KeyFn>(dlsym(kodi, "kodi_vega_key"));
  }
  if (fn)
    fn(name.c_str(), down ? 1 : 0);
}

} // namespace KodiServerTurboModule
