/*
 *  Copyright (C) 2026 Team Kodi
 *  This file is part of Kodi - https://kodi.tv
 *
 *  SPDX-License-Identifier: GPL-2.0-or-later
 *  See LICENSES/README.md for more information.
 */

#include "application/AppEnvironment.h"
#include "application/AppParams.h"
#include "commons/ilog.h"
#include "platform/linux/AppParamParserLinux.h"
#include "platform/xbmc.h"
#include "windowing/vega/VegaHost.h"

#include <clocale>
#include <cstdlib>
#include <string>

// libkodi is loaded into the Vega OS app process, which calls this on a
// thread of its own instead of a main().
extern "C" int kodi_vega_main(const KodiVegaHost* host,
                              const char* installDir,
                              const char* homeDir,
                              const char* tempDir)
{
  KODI::WINDOWING::VEGA::SetHost(host);

  setenv("KODI_HOME", installDir, 1);
  setenv("KODI_BIN_HOME", installDir, 1);
  setenv("HOME", homeDir, 1);
  setenv("TMPDIR", tempDir, 1);
  // OpenSSL was built with a build-host certificate path; use Kodi's bundle.
  setenv("SSL_CERT_FILE", (std::string(installDir) + "/system/certs/cacert.pem").c_str(), 1);
  setlocale(LC_NUMERIC, "C");

  char arg0[] = "kodi";
  char* argv[] = {arg0, nullptr};
  CAppParamParserLinux appParamParser;
  appParamParser.Parse(argv, 1);
  // The host forwards stdout to the device log, the only log a developer can
  // read on Vega OS.
  appParamParser.GetAppParams()->SetLogTarget("console");
  if (getenv("KODI_VEGA_DEBUG"))
    appParamParser.GetAppParams()->SetLogLevel(LOG_LEVEL_DEBUG);

  CAppEnvironment::SetUp(appParamParser.GetAppParams());
  const int status = XBMC_Run(true);
  CAppEnvironment::TearDown();
  return status;
}
