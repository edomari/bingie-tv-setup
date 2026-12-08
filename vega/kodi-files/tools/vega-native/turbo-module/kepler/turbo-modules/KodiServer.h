#pragma once

#include "generated/KodiServerSpec.h"

#include <string>

namespace KodiServerTurboModule {

class KodiServer : public KodiServerSpec {
public:
  KodiServer() = default;
  ~KodiServer() noexcept = default;

  void key(std::string name, bool down) override;

private:
  static void keyAnchor();
};

} // namespace KodiServerTurboModule
