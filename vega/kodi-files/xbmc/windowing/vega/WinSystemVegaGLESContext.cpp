/*
 *  Copyright (C) 2026 Team Kodi
 *  This file is part of Kodi - https://kodi.tv
 *
 *  SPDX-License-Identifier: GPL-2.0-or-later
 *  See LICENSES/README.md for more information.
 */

#include "WinSystemVegaGLESContext.h"

#include "VegaHost.h"
#include "WinEventsVega.h"
#include "cores/VideoPlayer/DVDCodecs/DVDFactoryCodec.h"
#include "cores/VideoPlayer/VideoRenderers/LinuxRendererGLES.h"
#include "cores/VideoPlayer/VideoRenderers/RenderFactory.h"
#include "rendering/gles/ScreenshotSurfaceGLES.h"
#include "settings/DisplaySettings.h"
#include "utils/log.h"
#include "windowing/GraphicContext.h"
#include "windowing/OSScreenSaver.h"
#include "windowing/WindowSystemFactory.h"

#include <atomic>
#include <dlfcn.h>

#include <GLES3/gl3.h>

using namespace KODI::WINDOWING::VEGA;

namespace
{
const KodiVegaHost* g_host = nullptr;
// Framebuffer the host currently has bound for Kodi; stands in for the
// default framebuffer, which Kodi never renders to on Vega.
std::atomic<GLuint> g_targetFbo{0};
} // namespace

const KodiVegaHost* KODI::WINDOWING::VEGA::GetHost()
{
  return g_host;
}

void KODI::WINDOWING::VEGA::SetHost(const KodiVegaHost* host)
{
  g_host = host;
}

// Kodi binds framebuffer 0 to get back to the screen. Redirect that to the
// host's buffer; all other bindings pass through unchanged.
extern "C" __attribute__((visibility("default"))) void glBindFramebuffer(GLenum target,
                                                                        GLuint framebuffer)
{
  using BindFn = void (*)(GLenum, GLuint);
  static BindFn real = reinterpret_cast<BindFn>(dlsym(RTLD_NEXT, "glBindFramebuffer"));
  real(target, framebuffer == 0 ? g_targetFbo.load() : framebuffer);
}

void CWinSystemVegaGLESContext::Register()
{
  CWindowSystemFactory::RegisterWindowSystem(CreateWinSystem);
}

std::unique_ptr<CWinSystemBase> CWinSystemVegaGLESContext::CreateWinSystem()
{
  return std::make_unique<CWinSystemVegaGLESContext>();
}

CWinSystemVegaGLESContext::CWinSystemVegaGLESContext()
{
  m_winEvents = std::make_unique<CWinEventsVega>();
}

bool CWinSystemVegaGLESContext::InitWindowSystem()
{
  if (!g_host || !g_host->make_current)
  {
    CLog::Log(LOGERROR, "VEGA: no host interface");
    return false;
  }

  VIDEOPLAYER::CRendererFactory::ClearRenderer();
  CDVDFactoryCodec::ClearHWAccels();
  CLinuxRendererGLES::Register();
  CScreenshotSurfaceGLES::Register();

  GLuint fbo = 0;
  if (!g_host->make_current(g_host->ctx, &fbo))
  {
    CLog::Log(LOGERROR, "VEGA: host could not make the GLES context current");
    return false;
  }
  g_targetFbo = fbo;
  glBindFramebuffer(GL_FRAMEBUFFER, 0);

  CLog::Log(LOGINFO, "VEGA: GLES context current, target {}x{} framebuffer {}", g_host->width,
            g_host->height, fbo);
  return CWinSystemBase::InitWindowSystem();
}

bool CWinSystemVegaGLESContext::DestroyWindowSystem()
{
  return CWinSystemBase::DestroyWindowSystem();
}

bool CWinSystemVegaGLESContext::CreateNewWindow(const std::string& name,
                                                bool fullScreen,
                                                RESOLUTION_INFO& res)
{
  const int w = g_host->width;
  const int h = g_host->height;

  UpdateDesktopResolution(res, "Vega", w, h, 60.0f, 0);
  res.bFullScreen = true;

  m_nWidth = static_cast<unsigned int>(w);
  m_nHeight = static_cast<unsigned int>(h);
  m_bWindowCreated = true;

  CDisplaySettings::GetInstance().GetResolutionInfo(RES_DESKTOP) = res;
  SetWindowResolution(w, h);
  CRenderSystemGLES::ResetRenderSystem(w, h);

  CLog::Log(LOGINFO, "VEGA: created GLES window {}x{}", w, h);
  return true;
}

bool CWinSystemVegaGLESContext::DestroyWindow()
{
  m_bWindowCreated = false;
  return true;
}

bool CWinSystemVegaGLESContext::ResizeWindow(int newWidth, int newHeight, int newLeft, int newTop)
{
  return true;
}

bool CWinSystemVegaGLESContext::SetFullScreen(bool fullScreen,
                                              RESOLUTION_INFO& res,
                                              bool blankOtherDisplays)
{
  return CreateNewWindow("", fullScreen, res);
}

bool CWinSystemVegaGLESContext::MessagePump()
{
  return m_winEvents->MessagePump();
}

void CWinSystemVegaGLESContext::PresentRenderImpl(bool rendered)
{
  if (!rendered)
    return;
  GLuint fbo = 0;
  if (g_host->present(g_host->ctx, &fbo))
  {
    g_targetFbo = fbo;
    glBindFramebuffer(GL_FRAMEBUFFER, 0);
  }
}

std::unique_ptr<KODI::WINDOWING::IOSScreenSaver> CWinSystemVegaGLESContext::GetOSScreenSaverImpl()
{
  return std::make_unique<KODI::WINDOWING::CDummyOSScreenSaver>();
}
