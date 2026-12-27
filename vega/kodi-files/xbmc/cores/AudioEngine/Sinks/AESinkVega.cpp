/*
 *  Copyright (C) 2026 Team Kodi
 *  This file is part of Kodi - https://kodi.tv
 *
 *  SPDX-License-Identifier: GPL-2.0-or-later
 *  See LICENSES/README.md for more information.
 */

#include "AESinkVega.h"

#include "cores/AudioEngine/AESinkFactory.h"
#include "cores/AudioEngine/Utils/AEUtil.h"
#include "dialogs/GUIDialogKaiToast.h"
#include "utils/log.h"
#include "windowing/vega/VegaHost.h"

#include <algorithm>
#include <atomic>
#include <climits>

using KODI::WINDOWING::VEGA::GetHost;

namespace
{
// Opening attempts that failed in a row. The system's audio service, once stuck, answers no app
// until the device restarts; tell the user instead of playing without sound.
std::atomic<int> g_failedOpens{0};
constexpr int FAILED_OPENS_TO_WARN = 2;

bool HostHasAudio()
{
  const KodiVegaHost* host = GetHost();
  return host && host->audio_open && host->audio_write && host->audio_delay_ms &&
         host->audio_drain && host->audio_close;
}
} // namespace

CAESinkVega::~CAESinkVega()
{
  Deinitialize();
}

void CAESinkVega::Register()
{
  AE::AESinkRegEntry entry;
  entry.sinkName = "VEGA";
  entry.createFunc = CAESinkVega::Create;
  entry.enumerateFunc = CAESinkVega::EnumerateDevicesEx;
  AE::CAESinkFactory::RegisterSink(entry);
}

std::unique_ptr<IAESink> CAESinkVega::Create(std::string& device, AEAudioFormat& desiredFormat)
{
  auto sink = std::make_unique<CAESinkVega>();
  if (sink->Initialize(desiredFormat, device))
    return sink;
  return {};
}

void CAESinkVega::EnumerateDevicesEx(AEDeviceInfoList& list, bool force)
{
  list.clear();
  if (!HostHasAudio())
    return;

  CAEDeviceInfo info;
  info.m_deviceName = "default";
  info.m_displayName = "Fire TV";
  info.m_displayNameExtra = "Vega OS audio";
  info.m_deviceType = AE_DEVTYPE_PCM;
  info.m_channels = AE_CH_LAYOUT_2_0;
  info.m_sampleRates = {44100, 48000};
  info.m_dataFormats = {AE_FMT_S16NE};
  info.m_wantsIECPassthrough = false;
  list.push_back(info);
}

bool CAESinkVega::Initialize(AEAudioFormat& format, std::string& device)
{
  if (!HostHasAudio())
    return false;

  format.m_dataFormat = AE_FMT_S16NE;
  if (format.m_sampleRate != 44100)
    format.m_sampleRate = 48000;
  format.m_channelLayout = AE_CH_LAYOUT_2_0;

  const KodiVegaHost* host = GetHost();
  if (!host->audio_open(host->ctx, static_cast<int>(format.m_sampleRate),
                        static_cast<int>(format.m_channelLayout.Count()), &m_bufferFrames))
  {
    CLog::Log(LOGERROR, "CAESinkVega: host could not open the audio output");
    if (++g_failedOpens == FAILED_OPENS_TO_WARN)
      CGUIDialogKaiToast::QueueNotification(CGUIDialogKaiToast::Error, "No sound",
                                            "The Fire TV's audio is stuck: restart the Fire TV",
                                            15000);
    return false;
  }

  g_failedOpens = 0;

  // Feed the output in chunks of a tenth of its buffer.
  format.m_frameSize = format.m_channelLayout.Count() * (CAEUtil::DataFormatToBits(format.m_dataFormat) >> 3);
  format.m_frames = std::max(256, m_bufferFrames / 10);
  m_format = format;
  m_open = true;

  CLog::Log(LOGINFO, "CAESinkVega: {} Hz, {} channels, {} frames buffered", format.m_sampleRate,
            format.m_channelLayout.Count(), m_bufferFrames);
  return true;
}

void CAESinkVega::Deinitialize()
{
  if (!m_open)
    return;
  m_open = false;
  const KodiVegaHost* host = GetHost();
  host->audio_close(host->ctx);
}

void CAESinkVega::GetDelay(AEDelayStatus& status)
{
  const KodiVegaHost* host = GetHost();
  const int ms = m_open ? host->audio_delay_ms(host->ctx) : 0;
  status.SetDelay(std::max(0, ms) / 1000.0);
}

double CAESinkVega::GetCacheTotal()
{
  return m_format.m_sampleRate ? static_cast<double>(m_bufferFrames) / m_format.m_sampleRate : 0.0;
}

unsigned int CAESinkVega::AddPackets(uint8_t** data, unsigned int frames, unsigned int offset)
{
  if (!m_open)
    return 0;
  const KodiVegaHost* host = GetHost();
  const uint8_t* buffer = data[0] + offset * m_format.m_frameSize;
  const int written =
      host->audio_write(host->ctx, buffer, static_cast<int>(frames * m_format.m_frameSize));
  if (written < 0)
    return INT_MAX;
  return static_cast<unsigned int>(written) / m_format.m_frameSize;
}

void CAESinkVega::Drain()
{
  if (!m_open)
    return;
  const KodiVegaHost* host = GetHost();
  host->audio_drain(host->ctx);
}
