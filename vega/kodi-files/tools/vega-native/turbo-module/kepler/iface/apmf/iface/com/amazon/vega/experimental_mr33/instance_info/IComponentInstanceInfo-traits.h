#pragma once

#include <cstdint>
#include <tuple>
#include <apmf/detail/abi_traits.h>
#include <apmf/detail/interface_traits.h>
#include <apmf/detail/data_object_traits.h>
#include <apmf/detail/string_view.h>
#include <apmf/iface/com/amazon/apmf/IStandard-traits.h>



namespace apmf::iface::com::amazon::vega::experimental_mr33::instance_info {
struct IComponentInstanceInfo;
}  // namespace apmf::iface::com::amazon::vega::experimental_mr33::instance_info

namespace apmf::method {
using getInstanceId = ::apmf::detail::MethodName<struct _apmf_getInstanceId>;
}  // namespace apmf::method

namespace apmf::detail {

template <>
struct InterfaceTraits<::apmf::iface::com::amazon::vega::experimental_mr33::instance_info::IComponentInstanceInfo> {
  static constexpr bool kIsInterface = true;
  static constexpr StringView kName = "com.amazon.vega.experimental_mr33.instance_info.IComponentInstanceInfo";
  using interface = ::apmf::iface::com::amazon::vega::experimental_mr33::instance_info::IComponentInstanceInfo;
  using parent = ::apmf::iface::com::amazon::apmf::IStandard;
  static constexpr int32_t kHash = -585735834;
  using Methods = ::std::tuple<
    ::apmf::method::getInstanceId
  >;

  using async = void;

  // Icom.amazon.vega.experimental_mr33.instance_info.IComponentInstanceInfo|Icom.amazon.apmf.IStandard[addRef|V![]release|V![]tryQueryInterface|?Zcom.amazon.apmf.IStandard[IinterfaceName|TIhash|7Iflags|7]][getInstanceId|4[]]
};





template<typename Implementation>
struct NonOverloadedMethodPtr<
  ::apmf::iface::com::amazon::vega::experimental_mr33::instance_info::IComponentInstanceInfo,
  ::apmf::method::getInstanceId,
  Implementation,
  ::std::void_t<decltype(&Implementation::getInstanceId)>> {
  static constexpr auto value = &Implementation::getInstanceId;
};

template<typename Implementation, typename MemFnPtr>
struct MethodPtr<
  ::apmf::iface::com::amazon::vega::experimental_mr33::instance_info::IComponentInstanceInfo,
  ::apmf::method::getInstanceId,
  Implementation,
  MemFnPtr,
  ::std::void_t<decltype(
    static_cast<MemFnPtr>(&Implementation::getInstanceId))>> {
  static constexpr MemFnPtr value = &Implementation::getInstanceId;
};

template<>
struct MethodTraits<
  ::apmf::iface::com::amazon::vega::experimental_mr33::instance_info::IComponentInstanceInfo,
  ::apmf::method::getInstanceId> {
  using Interface = ::apmf::iface::com::amazon::vega::experimental_mr33::instance_info::IComponentInstanceInfo;
  static constexpr bool kIsMethod = true;
  static constexpr StringView kName = "getInstanceId";
  static constexpr bool kIsInfallible = false;
  static constexpr bool kDefaultable = true;
};
}  // namespace apmf::detail
