/*
 *  Copyright (C) 2026 Team Kodi
 *  This file is part of Kodi - https://kodi.tv
 *
 *  SPDX-License-Identifier: GPL-2.0-or-later
 *  See LICENSES/README.md for more information.
 */

#pragma once

#include "rendering/gles/RenderSystemGLES.h"
#include "windowing/WinSystem.h"

#include <memory>
#include <string>

namespace KODI::WINDOWING::VEGA
{

/*!
 * \brief Window system for Vega OS: renders into the framebuffer the host
 * app binds (a graphics buffer shown through a surface view) and hands each
 * finished frame back to the host for presentation.
 */
class CWinSystemVegaGLESContext : public CWinSystemBase, public CRenderSystemGLES
{
public:
  CWinSystemVegaGLESContext();
  ~CWinSystemVegaGLESContext() override = default;

  static void Register();
  static std::unique_ptr<CWinSystemBase> CreateWinSystem();

  CRenderSystemBase* GetRenderSystem() override { return this; }

  bool InitWindowSystem() override;
  bool DestroyWindowSystem() override;

  bool CreateNewWindow(const std::string& name, bool fullScreen, RESOLUTION_INFO& res) override;
  bool DestroyWindow() override;
  bool ResizeWindow(int newWidth, int newHeight, int newLeft, int newTop) override;
  bool SetFullScreen(bool fullScreen, RESOLUTION_INFO& res, bool blankOtherDisplays) override;

  bool MessagePump() override;
  bool HasCursor() override { return false; }

  void Register(IDispResource* resource) override {}
  void Unregister(IDispResource* resource) override {}

  //! Frames rotate through several buffers, so the GUI redraws fully.
  int GetBufferAge() override { return 0; }

protected:
  std::unique_ptr<KODI::WINDOWING::IOSScreenSaver> GetOSScreenSaverImpl() override;
  void SetVSyncImpl(bool enable) override {}
  void PresentRenderImpl(bool rendered) override;
};

} // namespace KODI::WINDOWING::VEGA
