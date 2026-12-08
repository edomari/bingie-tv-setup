#pragma once

#include <apmf/detail/array.h>
#include <apmf/detail/array_view.h>
#include <apmf/detail/fixed_array.h>
#include <apmf/detail/ptr.h>
#include <apmf/detail/string.h>
#include <apmf/detail/string_view.h>
#include <apmf/detail/unique_ptr.h>
#include <apmf/detail/vtable.h>

#include <cstdint>
#include <limits>

#include <apmf/iface/com/amazon/apmf/IStandard-impl.h>
#include <apmf/iface/com/amazon/vega/experimental_mr33/instance_info/IComponentInstanceInfo-traits.h>


namespace apmf::detail {

template<>
struct VTable<::apmf::iface::com::amazon::vega::experimental_mr33::instance_info::IComponentInstanceInfo> final {
  using _apmf_Interface = ::apmf::iface::com::amazon::vega::experimental_mr33::instance_info::IComponentInstanceInfo;
  VTable<InterfaceTraits<_apmf_Interface>::parent> _apmf_parent_vtable;
  ::apmf::iface::com::amazon::apmf::IError* (*getInstanceId)(_apmf_Interface* const _apmf_receiver, ::std::uint64_t* _apmf_retval);
};

} // namespace apmf::detail

namespace apmf::iface::com::amazon::vega::experimental_mr33::instance_info {

struct IComponentInstanceInfo : ::apmf::iface::com::amazon::apmf::IStandard {
  ::std::uint64_t getInstanceId() {
    return ::apmf::detail::CallMethod<IComponentInstanceInfo, ::apmf::method::getInstanceId>(
            this);
  }


};

}  // namespace apmf::iface::com::amazon::vega::experimental_mr33::instance_info

namespace apmf::detail {

template<typename _apmf_Policy>
struct VTableImplementation<::apmf::iface::com::amazon::vega::experimental_mr33::instance_info::IComponentInstanceInfo, _apmf_Policy> {
  using _apmf_Interface = ::apmf::iface::com::amazon::vega::experimental_mr33::instance_info::IComponentInstanceInfo;
  
  using _apmf_Parent = InterfaceTraits<_apmf_Interface>::parent;
  using _apmf_VTable = ::apmf::detail::VTable<_apmf_Interface>;
  static ::apmf::iface::com::amazon::apmf::IError*
  getInstanceId(_apmf_Interface* const _apmf_receiver, ::std::uint64_t* _apmf_retval) {
  using _apmf_Mi = typename _apmf_Policy::template MethodImplementation<
    _apmf_Interface, ::apmf::method::getInstanceId>;
  return _apmf_Mi::Call(
    [](auto const _apmf_i) constexpr -> typename _apmf_Mi::MemFn {
      // IF YOU GET A COMPILE ERROR IN THIS FUNCTION, IT IS
      // ALMOST CERTAINLY BECAUSE YOU ARE TRYING TO IMPLEMENT AN
      // INTERFACE BUT DON'T HAVE A METHOD WITH THE RIGHT SIGNATURE
      // IN YOUR IMPLEMENTATION CLASS.  SEE THE AUTO-GENERATED
      // SKELETON FILES FOR YOUR INTERFACE FOR CORRECT EXAMPLES
      // OF HOW TO DECLARE IMPLEMENTATIONS.
      using _apmf_I = ::std::decay_t<decltype(*_apmf_i)>;
      // ^^^^ force delayed template expansion
      static_assert(::std::is_same_v<_apmf_I,
        typename _apmf_Policy::Implementation>);
      if constexpr (_apmf_Mi::kMethodNameStyle ==
          ::apmf::detail::MethodNameStyle::SHORT) {
        constexpr auto _apmf_memfn =
          &_apmf_I::getInstanceId;
        typename _apmf_Mi::MemFn const _apmf_memfn_check = _apmf_memfn;
        static_cast<void>(_apmf_memfn_check);
        return _apmf_memfn;
      } else if constexpr (_apmf_Mi::kMethodNameStyle ==
          ::apmf::detail::MethodNameStyle::LONG) {
        return &_apmf_I::getInstanceId;
      } else {  // Lambda cases
         return &_apmf_I::operator();
      }
    },
    _apmf_receiver,
            ::apmf::detail::Out(&_apmf_retval));
  }   

  static constexpr _apmf_VTable _apmf_vtable = {
    VTableImplementation<_apmf_Parent, _apmf_Policy>::_apmf_vtable,
    getInstanceId,
  };
};

} // namespace apmf::detail
