#pragma once

#include "generated/KodiServerSpec.h"

#include <string>

namespace KodiServerTurboModule {

class KodiServer : public KodiServerSpec {
public:
  KodiServer() = default;
  ~KodiServer() noexcept = default;

  std::string start(std::string root, double port) override;
};

} // namespace KodiServerTurboModule
