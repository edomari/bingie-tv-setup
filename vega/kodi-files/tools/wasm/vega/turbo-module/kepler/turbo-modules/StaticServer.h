/*
 *  Copyright (C) 2026 Team Kodi
 *  This file is part of Kodi - https://kodi.tv
 *
 *  SPDX-License-Identifier: GPL-2.0-or-later
 *  See LICENSES/README.md for more information.
 */

#pragma once

#include <string>

namespace kodi_vega
{

// Serves the files under root on 127.0.0.1:port from a background thread,
// with the COOP/COEP headers that make the page cross-origin isolated.
// Returns an empty string on success, otherwise the error. Calling it again
// after a successful start is a no-op.
std::string StartStaticServer(const std::string& root, int port);

} // namespace kodi_vega
