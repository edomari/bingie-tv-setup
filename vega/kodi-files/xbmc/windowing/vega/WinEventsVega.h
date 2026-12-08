/*
 *  Copyright (C) 2026 Team Kodi
 *  This file is part of Kodi - https://kodi.tv
 *
 *  SPDX-License-Identifier: GPL-2.0-or-later
 *  See LICENSES/README.md for more information.
 */

#pragma once

#include "windowing/WinEvents.h"
#include "windowing/XBMC_events.h"

#include <deque>
#include <mutex>

class CWinEventsVega : public IWinEvents
{
public:
  bool MessagePump() override;
  static void Push(const XBMC_Event& event);

private:
  static std::mutex m_mutex;
  static std::deque<XBMC_Event> m_events;
};
