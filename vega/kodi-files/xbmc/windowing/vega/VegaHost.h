/*
 *  Copyright (C) 2026 Team Kodi
 *  This file is part of Kodi - https://kodi.tv
 *
 *  SPDX-License-Identifier: GPL-2.0-or-later
 *  See LICENSES/README.md for more information.
 */

#pragma once

/*!
 * \brief C interface between libkodi and the Vega OS app that hosts it.
 *
 * The host (tools/vega-native) owns every Vega OS object: the surface view,
 * the GLES context and the graphics buffers frames are presented from. Kodi
 * renders with plain GLES into whatever framebuffer the host makes current.
 */
extern "C"
{
  struct KodiVegaHost
  {
    void* ctx;
    int width;
    int height;
    /*! Make the GLES context current on the calling thread, bound to a free
     *  target buffer, and store its framebuffer object (which may be 0) in
     *  fbo. Returns false on failure. */
    bool (*make_current)(void* ctx, unsigned int* fbo);
    /*! Present the buffer rendered since the last call and bind the next one,
     *  storing the framebuffer object to render into next in fbo. */
    bool (*present)(void* ctx, unsigned int* fbo);

    /*! Open the audio output for interleaved signed 16-bit PCM. Stores the
     *  output's total buffer size in frames. Returns false on failure. */
    bool (*audio_open)(void* ctx, int sampleRate, int channels, int* bufferFrames);
    /*! Write PCM; blocks while the output is full. Returns the bytes taken,
     *  or -1 on error. */
    int (*audio_write)(void* ctx, const void* data, int bytes);
    /*! Milliseconds until audio written now becomes audible. */
    int (*audio_delay_ms)(void* ctx);
    /*! Play out what has been written. */
    void (*audio_drain)(void* ctx);
    void (*audio_close)(void* ctx);
  };

  /*! Runs Kodi on the calling thread until it exits. */
  __attribute__((visibility("default"))) int kodi_vega_main(const KodiVegaHost* host,
                                                             const char* installDir,
                                                             const char* homeDir,
                                                             const char* tempDir);

  /*! Feeds a remote button to Kodi. name is the React Native TV event type
   *  ("up", "select", "back", "playpause", ...), or "app_background" / "app_foreground" when the
   *  app leaves or returns to the screen. Safe to call from any thread. */
  __attribute__((visibility("default"))) void kodi_vega_key(const char* name, int down);
}

namespace KODI::WINDOWING::VEGA
{
const KodiVegaHost* GetHost();
void SetHost(const KodiVegaHost* host);
} // namespace KODI::WINDOWING::VEGA
