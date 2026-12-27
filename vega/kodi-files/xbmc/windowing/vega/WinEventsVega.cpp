/*
 *  Copyright (C) 2026 Team Kodi
 *  This file is part of Kodi - https://kodi.tv
 *
 *  SPDX-License-Identifier: GPL-2.0-or-later
 *  See LICENSES/README.md for more information.
 */

#include "WinEventsVega.h"

#include "ServiceBroker.h"
#include "VegaHost.h"
#include "application/AppInboundProtocol.h"
#include "application/ApplicationComponents.h"
#include "application/ApplicationPlayer.h"
#include "cores/AudioEngine/Interfaces/AE.h"
#include "input/keyboard/XBMC_keysym.h"
#include "messaging/ApplicationMessenger.h"
#include "utils/log.h"

#include <atomic>
#include <cstring>

std::mutex CWinEventsVega::m_mutex;
std::deque<XBMC_Event> CWinEventsVega::m_events;

namespace
{
struct KeyMapping
{
  const char* name;
  XBMCKey sym;
  uint16_t unicode;
};

// Remote buttons as React Native for Vega names them, mapped to the keys
// Kodi's default keymap binds.
constexpr KeyMapping KEYS[] = {
    {"up", XBMCK_UP, 0},
    {"down", XBMCK_DOWN, 0},
    {"left", XBMCK_LEFT, 0},
    {"right", XBMCK_RIGHT, 0},
    {"select", XBMCK_RETURN, 0},
    {"back", XBMCK_BROWSER_BACK, 0},
    {"menu", XBMCK_c, 'c'},
    {"playpause", XBMCK_MEDIA_PLAY_PAUSE, 0},
    {"play", XBMCK_MEDIA_PLAY_PAUSE, 0},
    {"pause", XBMCK_MEDIA_PLAY_PAUSE, 0},
    {"rewind", XBMCK_MEDIA_REWIND, 0},
    {"fastforward", XBMCK_MEDIA_FASTFORWARD, 0},
    {"forward", XBMCK_MEDIA_FASTFORWARD, 0},
    {"skip_backward", XBMCK_MEDIA_PREV_TRACK, 0},
    {"skip_forward", XBMCK_MEDIA_NEXT_TRACK, 0},
    // Kodi's own volume: the only one there is on a screen the remote cannot control.
    {"volume_up", XBMCK_VOLUME_UP, 0},
    {"volume_down", XBMCK_VOLUME_DOWN, 0},
    {"mute", XBMCK_VOLUME_MUTE, 0},
};

bool g_resumePlayback = false; // main thread only
// Not IAE::IsSuspended(): pausing a stream of the suspended engine resets that.
std::atomic<bool> g_audioSuspended{false};

// Another app is in front. An output left open there keeps the audio focus and, if Vega OS then
// ends the app, the system's audio service can stop answering every app until a restart.
void OnBackground()
{
  // At once and from this thread: frames, and with them messages, are slow in the background.
  IAE* ae = CServiceBroker::GetActiveAE();
  if (ae && !g_audioSuspended.exchange(true))
    ae->Suspend();

  static KODI::MESSAGING::ThreadMessageCallback pausePlayback{
      [](void*)
      {
        const auto player = CServiceBroker::GetAppComponents().GetComponent<CApplicationPlayer>();
        if (player->IsPlaying() && !player->IsPaused())
        {
          g_resumePlayback = true;
          CServiceBroker::GetAppMessenger()->SendMsg(TMSG_MEDIA_PAUSE_IF_PLAYING);
        }
      },
      nullptr};
  if (const auto messenger = CServiceBroker::GetAppMessenger())
    messenger->PostMsg(TMSG_CALLBACK, -1, -1, &pausePlayback);
}

void OnForeground()
{
  static KODI::MESSAGING::ThreadMessageCallback resumePlayback{
      [](void*)
      {
        IAE* ae = CServiceBroker::GetActiveAE();
        if (ae && g_audioSuspended.exchange(false))
          ae->Resume();
        const bool resume = g_resumePlayback;
        g_resumePlayback = false;
        const auto player = CServiceBroker::GetAppComponents().GetComponent<CApplicationPlayer>();
        if (resume && player->IsPlaying())
          CServiceBroker::GetAppMessenger()->SendMsg(TMSG_MEDIA_UNPAUSE);
      },
      nullptr};
  if (const auto messenger = CServiceBroker::GetAppMessenger())
    messenger->PostMsg(TMSG_CALLBACK, -1, -1, &resumePlayback);
}
} // namespace

void CWinEventsVega::Push(const XBMC_Event& event)
{
  std::lock_guard lock(m_mutex);
  m_events.push_back(event);
}

bool CWinEventsVega::MessagePump()
{
  bool handled = false;
  for (;;)
  {
    XBMC_Event event{};
    {
      std::lock_guard lock(m_mutex);
      if (m_events.empty())
        break;
      event = m_events.front();
      m_events.pop_front();
    }
    if (auto appPort = CServiceBroker::GetAppPort())
      handled |= appPort->OnEvent(event);
  }
  return handled;
}

extern "C" void kodi_vega_key(const char* name, int down)
{
  if (!name)
    return;
  CLog::Log(LOGDEBUG, "Vega key: {} {}", name, down ? "down" : "up");
  // Not buttons: the app's state, sent the same way.
  if (std::strcmp(name, "app_background") == 0)
    return OnBackground();
  if (std::strcmp(name, "app_foreground") == 0)
    return OnForeground();

  for (const auto& key : KEYS)
  {
    if (std::strcmp(key.name, name) != 0)
      continue;
    XBMC_Event event{};
    event.type = down ? XBMC_KEYDOWN : XBMC_KEYUP;
    event.key.keysym.sym = key.sym;
    event.key.keysym.unicode = key.unicode;
    CWinEventsVega::Push(event);
    return;
  }
}
