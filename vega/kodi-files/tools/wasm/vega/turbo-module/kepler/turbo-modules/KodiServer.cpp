#include "KodiServer.h"

#include "StaticServer.h"

namespace KodiServerTurboModule {

std::string KodiServer::start(std::string root, double port) {
  return kodi_vega::StartStaticServer(root, static_cast<int>(port));
}

} // namespace KodiServerTurboModule
