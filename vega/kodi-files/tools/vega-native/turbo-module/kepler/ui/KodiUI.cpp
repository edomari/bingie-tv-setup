// Native React Native UI component "KodiSurfaceView": a media surface view
// (placed behind the UI and hole-punched) showing frames libkodi renders with
// GLES into offscreen graphics buffers.

#include <apmf/log.h>

#include <apmf/apmf_base.h>
#include <apmf/array_view.h>
#include <apmf/component.h>
#include <apmf/data_object.h>
#include <apmf/process.h>
#include <apmf/ptr.h>
#include <apmf/string.h>
#include <apmf/string_view.h>

#include <apmf/iface/com/amazon/apmf/InvalidArgumentError.h>
#include <apmf/iface/com/amazon/apmf/ISubscription.h>
#include <apmf/iface/com/amazon/kepler/audio/IAudioFocus.h>
#include <apmf/iface/com/amazon/kepler/audio/IAudioFocusAttributes.h>
#include <apmf/iface/com/amazon/kepler/audio/IAudioFocusAttributesBuilder.h>
#include <apmf/iface/com/amazon/kepler/audio/IAudioFocusSession.h>
#include <apmf/iface/com/amazon/kepler/audio/IAudioStream.h>
#include <apmf/iface/com/amazon/kepler/audio/IAudioStreamPlayback.h>
#include <apmf/iface/com/amazon/kepler/audio/IAudioStreamEventListener.h>
#include <apmf/iface/com/amazon/kepler/audio/IAudioStreamPlaybackBuilder.h>
#include <apmf/iface/com/amazon/kepler/audio/IFocusChangedListener.h>
#include <apmf/iface/com/amazon/kepler/buffer/IBufferGroup.h>
#include <apmf/iface/com/amazon/kepler/graphics/BufferUsage.h>
#include <apmf/iface/com/amazon/kepler/graphics/ContextConfigAttributes.h>
#include <apmf/iface/com/amazon/kepler/graphics/IBufferReleaseListener.h>
#include <apmf/iface/com/amazon/kepler/graphics/IContext.h>
#include <apmf/iface/com/amazon/kepler/graphics/IContextConfig.h>
#include <apmf/iface/com/amazon/kepler/graphics/IDisplayController.h>
#include <apmf/iface/com/amazon/kepler/graphics/IGpuDevice.h>
#include <apmf/iface/com/amazon/kepler/graphics/IGraphicsModule.h>
#include <apmf/iface/com/amazon/kepler/graphics/IGlGraphicsSurface.h>
#include <apmf/iface/com/amazon/kepler/graphics/IGraphicsSurface.h>
#include <apmf/iface/com/amazon/kepler/graphics/IMediaSurface.h>
#include <apmf/iface/com/amazon/kepler/graphics/ITargetProperties.h>
#include <apmf/iface/com/amazon/kepler/pkg/Component.h>
#include <apmf/iface/com/amazon/kepler/runtime/IComponentInstance.h>
#include <apmf/iface/com/amazon/kepler/uitoolkit/react/IJsObject.h>
#include <apmf/iface/com/amazon/kepler/uitoolkit/react/ILayout.h>
#include <apmf/iface/com/amazon/kepler/uitoolkit/react/ILayoutDelegate.h>
#include <apmf/iface/com/amazon/kepler/uitoolkit/react/IFrame.h>
#include <apmf/iface/com/amazon/kepler/uitoolkit/react/IPropsDelegate.h>
#include <apmf/iface/com/amazon/kepler/uitoolkit/react/IPropsRegistry.h>
#include <apmf/iface/com/amazon/kepler/uitoolkit/react/IPropsRegistryBuilder.h>
#include <apmf/iface/com/amazon/kepler/uitoolkit/react/IViewManager.h>
#include <apmf/iface/com/amazon/kepler/uitoolkit/react/IViewManagerFactory.h>
#include <apmf/iface/com/amazon/kepler/uitoolkit/view/IKeplerMediaSurfaceProvider.h>
#include <apmf/iface/com/amazon/kepler/uitoolkit/view/ISurfaceView.h>
#include <apmf/iface/com/amazon/kepler/uitoolkit/view/ISurfaceViewListener.h>
#include <apmf/iface/com/amazon/kepler/uitoolkit/view/IView.h>
#include <apmf/iface/com/amazon/kepler/uitoolkit/view/IViewModule.h>
#include <apmf/iface/com/amazon/vega/app_framework/instance_info/IComponentInstanceInfo.h>
#include <apmf/iface/com/amazon/vega/experimental_mr33/instance_info/IComponentInstanceInfo.h>

#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdlib>
#include <dlfcn.h>
#include <exception>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#include <cstdio>
#include <unistd.h>

namespace kg = apmf::iface::com::amazon::kepler::graphics;
namespace kb = apmf::iface::com::amazon::kepler::buffer;
namespace ka = apmf::iface::com::amazon::kepler::audio;
namespace kr = apmf::iface::com::amazon::kepler::runtime;
namespace kp = apmf::iface::com::amazon::kepler::pkg;
namespace kv = apmf::iface::com::amazon::kepler::uitoolkit::view;
namespace kreact = apmf::iface::com::amazon::kepler::uitoolkit::react;
namespace ki = apmf::iface::com::amazon::vega::experimental_mr33::instance_info;
namespace kia = apmf::iface::com::amazon::vega::app_framework::instance_info;

APMF_DEFINE_LOGGER(KodiUiLogger, "tv.kodi.vega.ui");

namespace kodi_ui {
namespace {

using namespace apmf::log_levels;
void Log(const std::string& msg) { APMF_LOG(KodiUiLogger, INFO) << "[kodi-ui] " << msg; }

struct Instance : apmf::ApmfBase<Instance, kr::IComponentInstance, ki::IComponentInstanceInfo, kia::IComponentInstanceInfo> {
  Instance(std::string c, std::string p, uint64_t id) : componentId(std::move(c)), packageId(std::move(p)), instanceId(id) {}
  apmf::Ptr<kp::Component> getComponent() {
    return apmf::MakeBuilderFor<kp::Component>()
        ->componentId(kp::ComponentId{componentId})
        ->packageId(kp::PackageId{packageId})
        ->componentType(kp::ComponentType{"INTERACTIVE"})
        ->build()
        .QueryInterface<kp::Component>();
  }
  uint64_t getInstanceId() { return instanceId; }
  std::string componentId, packageId;
  uint64_t instanceId;
};

// Buffers handed back by the display, ready to be rendered into again.
struct ReleaseQueue : apmf::ApmfBase<ReleaseQueue, kg::IBufferReleaseListener> {
  void onBufferRelease(apmf::View<kb::IBufferGroup> buffer) {
    std::lock_guard<std::mutex> lock(mutex);
    released.push_back(buffer.get());
    cv.notify_all();
  }
  std::mutex mutex;
  std::condition_variable cv;
  std::vector<void*> released;
};

using PFNGLFINISH = void (*)();
using PFNGLGETINTEGERV = void (*)(unsigned int, int*);
using PFNGLFLUSH = void (*)();

// The C interface libkodi expects (xbmc/windowing/vega/VegaHost.h).
struct KodiVegaHost {
  void* ctx;
  int width;
  int height;
  bool (*make_current)(void* ctx, unsigned int* fbo);
  bool (*present)(void* ctx, unsigned int* fbo);
  bool (*audio_open)(void* ctx, int sampleRate, int channels, int* bufferFrames);
  int (*audio_write)(void* ctx, const void* data, int bytes);
  int (*audio_delay_ms)(void* ctx);
  void (*audio_drain)(void* ctx);
  void (*audio_close)(void* ctx);
};

struct AudioEvents : apmf::ApmfBase<AudioEvents, ka::IAudioStreamEventListener, ka::IFocusChangedListener> {
  void onStreamDied() {
    died = true;
    Log("audio stream died");
  }
  void onStreamRecovered() {
    died = false;
    Log("audio stream recovered");
  }
  void onDrainFinished() {}
  void onMuteStateChanged(bool muted) { Log(std::string("audio stream ") + (muted ? "muted" : "unmuted")); }
  void onBufferUnderrun(int32_t frames) {
    if (underruns++ % 100 == 0)
      Log("audio underrun of " + std::to_string(frames) + " frames (" + std::to_string(underruns) + " total)");
  }
  void onFocusGranted() { Log("audio focus granted"); }
  void onFocusDucked() { Log("audio focus ducked"); }
  void onFocusPaused() { Log("audio focus paused"); }
  void onFocusStopped() { Log("audio focus stopped"); }
  void onFocusReleased() { Log("audio focus released"); }
  void onFocusMuted() { Log("audio focus muted"); }
  std::atomic<bool> died{false};
  std::atomic<unsigned> underruns{0};
};

// Kodi's audio output: a Vega OS PCM playback stream under media audio focus.
struct AudioOut {
  using Clock = std::chrono::steady_clock;

  apmf::Ptr<ka::IAudioFocusSession> session;
  apmf::Ptr<ka::IAudioStreamPlayback> playback;
  apmf::Ptr<AudioEvents> events;
  apmf::Ptr<apmf::iface::com::amazon::apmf::ISubscription> focusSub, streamSub;
  int sampleRate = 0;
  int frameBytes = 0;
  bool opened = false;
  bool started = false;
  unsigned writeFailures = 0;
  int64_t lastPresented = -1;
  Clock::time_point lastProgress;
  // Kodi's periods do not match the stream's buffers; only whole buffers are
  // written to the stream.
  std::vector<uint8_t> stage;
  size_t nativeBytes = 0;
  // The delay is worked out here. While the stream was asked for it with every
  // packet, the system's audio service stopped answering within minutes, until
  // the device restarted.
  Clock::time_point playEnd;
  Clock::duration bufferTime{0}, ringTime{0};
  int latencyMs = 0;
  unsigned buffersSent = 0;

  bool open(int rate, int channels, int* bufferFrames) {
    close();
    try {
      auto process = apmf::GetProcessObject();
      auto focus = process->getComponent("/com.amazon.kepler.audiofocus").QueryInterface<ka::IAudioFocus>();
      auto stream = process->getComponent("/com.amazon.kepler.audiostream").QueryInterface<ka::IAudioStream>();
      events = apmf::Ptr<AudioEvents>::Make();

      auto attrBuilder = focus->makeAudioFocusAttributesBuilder();
      attrBuilder->usage(ka::AudioUsage{"MEDIA"});
      auto focusAttributes = attrBuilder->build();
      session = focus->makeAudioFocusSession();
      focusSub = session->addFocusChangedListener(events);
      session->requestAudioFocus(focusAttributes);

      ka::AudioConfig config{rate, ka::SampleFormat{"PCM_16_BIT"},
                             ka::ChannelMask{channels == 1 ? "MASK_MONO" : "MASK_STEREO"},
                             ka::SampleLayout::INTERLEAVED};
      ka::AudioAttributes attributes{ka::AudioContentType{"MOVIE"}, ka::AudioUsage{"MEDIA"}, {}, {}};
      int32_t minFrames = 0, minCount = 0;
      stream->queryMinimumBufferInfo(config, attributes, &minFrames, &minCount);

      auto builder = stream->makeAudioPlaybackBuilder();
      builder->audioConfig(config);
      builder->audioAttributes(attributes);
      builder->framesPerBuffer(minFrames);
      builder->bufferCount(std::max(minCount, 8));
      builder->audioFocusSessionId(session->getSessionId());
      playback = builder->build();
      if (!playback->initCheck()) {
        Log("audio stream failed initCheck");
        close();
        return false;
      }
      opened = true;
      streamSub = playback->addAudioStreamEventListener(events);
      sampleRate = rate;
      frameBytes = channels * 2;
      nativeBytes = static_cast<size_t>(minFrames) * frameBytes;
      stage.clear();
      stage.reserve(nativeBytes);
      bufferTime = std::chrono::microseconds(1000000LL * minFrames / rate);
      ringTime = bufferTime * std::max(minCount, 8);
      *bufferFrames = minFrames * std::max(minCount, 8);
      Log("audio open " + std::to_string(rate) + " Hz, " + std::to_string(channels) + " ch, " +
          std::to_string(minFrames) + " x " + std::to_string(std::max(minCount, 8)) + " frames");
      return true;
    } catch (const std::exception& e) {
      Log(std::string("audio open failed: ") + e.what());
      close();
      return false;
    }
  }

  bool start() {
    try {
      playback->start();
    } catch (const std::exception& e) {
      Log(std::string("audio start failed: ") + e.what());
      return false;
    }
    started = true;
    lastPresented = -1;
    lastProgress = Clock::now();
    playEnd = lastProgress;
    buffersSent = 0;
    return true;
  }

  // Accounts for a buffer the stream took; a write that had to wait left the ring full.
  void sent(Clock::time_point before) {
    const auto now = Clock::now();
    const bool waited = now - before > std::chrono::milliseconds(2);
    playEnd = std::max(playEnd, now) + bufferTime;
    if (waited || playEnd > now + ringTime)
      playEnd = now + ringTime;
    // The latency is known only once the stream runs.
    if (++buffersSent == 1 || buffersSent == 32) {
      try {
        latencyMs = playback->getLatencyInMs();
      } catch (const std::exception&) {
      }
      Log("audio latency " + std::to_string(latencyMs) + " ms");
    }
  }

  // The stream stops consuming data after it has run dry (Kodi drains it
  // when idle); a write then blocks until the IPC call times out.
  void restartIfStalled() {
    int64_t presented = -1;
    try {
      presented = playback->getPresentedFrameCount();
    } catch (const std::exception&) {
    }
    const auto now = Clock::now();
    if (presented != lastPresented) {
      lastPresented = presented;
      lastProgress = now;
      return;
    }
    if (now - lastProgress < std::chrono::milliseconds(300))
      return;
    Log("audio stream stalled, restarting it");
    try {
      playback->pause();
    } catch (const std::exception&) {
    }
    start();
  }

  // Sends the staged buffer; false if the stream took none of it for a second.
  bool flushStage() {
    const auto deadline = Clock::now() + std::chrono::seconds(1);
    do {
      if (events->died)
        return false;
      std::string why;
      const auto before = Clock::now();
      try {
        const int n = playback->write(apmf::ArrayView<const uint8_t>(stage.data(), stage.size()));
        if (n > 0) {
          stage.erase(stage.begin(), stage.begin() + std::min(static_cast<size_t>(n), stage.size()));
          if (stage.empty()) {
            sent(before);
            return true;
          }
          continue;
        }
        why = "returned " + std::to_string(n);
      } catch (const std::exception& e) {
        why = std::string("threw ") + e.what();
      }
      if (writeFailures++ % 500 < 3)
        Log("audio write of " + std::to_string(stage.size()) + " bytes " + why);
      restartIfStalled();
      std::this_thread::sleep_for(std::chrono::milliseconds(5));
    } while (Clock::now() < deadline);
    return false;
  }

  // Returns the bytes taken, 0 if the stream could not take any for a second
  // (Kodi then reopens the sink), or -1 without a stream.
  int write(const void* data, int bytes) {
    if (!playback)
      return -1;
    if (!started && !start())
      return 0;
    if (stage.size() == nativeBytes && !flushStage())
      return 0;
    const size_t n = std::min(static_cast<size_t>(bytes), nativeBytes - stage.size());
    const uint8_t* p = static_cast<const uint8_t*>(data);
    stage.insert(stage.end(), p, p + n);
    if (stage.size() == nativeBytes)
      flushStage();
    return static_cast<int>(n);
  }

  int delayMs() {
    if (!playback || !started)
      return 0;
    const auto queued = std::max(playEnd - Clock::now(), Clock::duration::zero());
    const int staged = static_cast<int>(stage.size()) / frameBytes * 1000 / sampleRate;
    return latencyMs + staged +
           static_cast<int>(std::chrono::duration_cast<std::chrono::milliseconds>(queued).count());
  }

  // Plays out what is queued, then stops the stream; the next write starts it.
  void drain() {
    if (!playback || !started)
      return;
    if (!stage.empty()) {
      stage.resize(nativeBytes, 0);
      flushStage();
    }
    stage.clear();
    try {
      std::this_thread::sleep_until(playEnd);
      playback->pause();
      playback->flush();
    } catch (const std::exception& e) {
      Log(std::string("audio drain: ") + e.what());
    }
    started = false;
  }

  void close() {
    // Every step on its own: a failing one must not leave the stream or the focus behind.
    auto step = [](const char* what, auto&& action) {
      try {
        action();
      } catch (const std::exception& e) {
        Log(std::string("audio close, ") + what + ": " + e.what());
      }
    };
    if (playback && opened) {
      if (started)
        step("pause", [&] { playback->pause(); });
      step("flush", [&] { playback->flush(); });
      step("stop", [&] { playback->stop(); });
      Log("audio closed");
    }
    if (session)
      step("release focus", [&] { session->releaseAudioFocus(); });
    stage.clear();
    streamSub = nullptr;
    focusSub = nullptr;
    playback = nullptr;
    session = nullptr;
    events = nullptr;
    started = false;
    opened = false;
  }
};
using KodiMainFn = int (*)(const KodiVegaHost*, const char*, const char*, const char*);

constexpr int W = 1920, H = 1080, N = 3;

struct Renderer {
  std::mutex mutex;
  apmf::Ptr<kg::IMediaSurface> mediaSurface;
  std::string componentId, packageId, instanceId;
  bool started = false;

  // Owned by Kodi's thread once it starts.
  apmf::Ptr<kg::IContext> context;
  apmf::Ptr<kg::ITargetProperties> targetProperties;
  std::vector<apmf::Ptr<kb::IBufferGroup>> buffers;
  std::vector<apmf::Ptr<kg::IGraphicsSurface>> targets;
  std::vector<bool> free;
  apmf::Ptr<ReleaseQueue> releases;
  apmf::Ptr<apmf::iface::com::amazon::apmf::ISubscription> releaseSub;
  PFNGLFINISH glFinish = nullptr;
  PFNGLGETINTEGERV glGetIntegerv = nullptr;
  int current = 0;
  uint64_t frames = 0;
  uint64_t failures = 0;
  KodiVegaHost host{};
  AudioOut audio;

  void maybeStart() {
    if (started || !mediaSurface || instanceId.empty())
      return;
    started = true;
    std::thread(&Renderer::runKodi, this).detach();
  }

  void collectReleases() {
    for (void* r : releases->released)
      for (int k = 0; k < N; ++k)
        if (buffers[k].get() == r)
          free[k] = true;
    releases->released.clear();
  }

  // Binds target `i` for drawing and stores its framebuffer object in fbo.
  bool bind(int i, unsigned int* fbo) {
    context->makeCurrent(targets[i]);
    targets[i]->prepareToDraw({});
    auto gl = targets[i].TryQueryInterface<kg::IGlGraphicsSurface>();
    if (!gl) {
      Log("target has no GL framebuffer");
      return false;
    }
    // getFrameBufferObject() reports 0 for offscreen surfaces even though
    // makeCurrent() binds a real framebuffer object; use the binding GL has.
    int bound = 0;
    glGetIntegerv(0x8CA6 /* GL_FRAMEBUFFER_BINDING */, &bound);
    *fbo = bound > 0 ? static_cast<unsigned int>(bound) : static_cast<unsigned int>(gl->getFrameBufferObject());
    return true;
  }

  bool makeCurrent(unsigned int* fbo) {
    try {
      void* gles = dlopen("libGLESv2.so.2", RTLD_NOW | RTLD_GLOBAL);
      glFinish = reinterpret_cast<PFNGLFINISH>(dlsym(gles, "glFinish"));
      glGetIntegerv = reinterpret_cast<PFNGLGETINTEGERV>(dlsym(gles, "glGetIntegerv"));

      auto module = apmf::GetProcessObject()->getComponent("/com.amazon.kepler.graphics").QueryInterface<kg::IGraphicsModule>();
      auto controller = module->createDisplayControllerForApp(
          apmf::Ptr<Instance>::Make(componentId, packageId, std::strtoull(instanceId.c_str(), nullptr, 10)), nullptr);
      auto gpu = module->createGpuDeviceUsingOpenGlesApi(controller);
      auto config = gpu->createContextConfig(apmf::MakeBuilderFor<kg::ContextConfigAttributes>()
                                                 ->numRedBits(8)->numGreenBits(8)->numBlueBits(8)->numAlphaBits(8)
                                                 ->numDepthBits(-1)->numStencilBits(-1)->numSamplesPerPixel(-1)
                                                 ->needPackedDepthStencilBuffer(false)
                                                 ->presentationMode(kg::PresentationMode{"SYSTEM_DEFAULT"})
                                                 ->compressionPolicy(kg::CompressionPolicy{"SYSTEM_DEFAULT"})
                                                 ->isLossyCompressionOk(false)
                                                 ->build()
                                                 .QueryInterface<kg::ContextConfigAttributes>());
      context = gpu->createContext(nullptr, config);
      // GLES renders with the origin at the bottom left; the display scans
      // buffers out from the top.
      targetProperties = module->createTargetProperties();
      targetProperties->setOrigin(kg::BufferOrigin{1 /* BOTTOM_LEFT */});
      auto usage = apmf::MakeBuilderFor<kg::BufferUsage>()
                       ->scanOut(true)->gpuWrite(true)->gpuRead(true)
                       ->cameraWrite(false)->cameraRead(false)->secured(false)
                       ->softwareReadOften(false)->softwareWriteOften(false)
                       ->softwareReadRarely(false)->softwareWriteRarely(false)
                       ->hardwareVideoDecoder(false)->hardwareVideoEncoder(false)->decrypt(false)
                       ->build()
                       .QueryInterface<kg::BufferUsage>();
      for (int i = 0; i < N; ++i) {
        buffers.push_back(module->createGraphicsBuffer(W, H, kg::BufferPixelFormat{"XR24"}, kg::BufferMime{"NONE"}, usage));
        targets.push_back(gpu->createOffscreenSurface(buffers.back(), config));
      }
      free.assign(N, true);
      releases = apmf::Ptr<ReleaseQueue>::Make();
      releaseSub = mediaSurface->addBufferReleaseListener(releases);
      // Exercise every target once before Kodi touches the context.
      for (int i = 0; i < N; ++i) {
        try {
          unsigned int probe = 0;
          bind(i, &probe);
          targets[i]->endDraw();
          Log("target " + std::to_string(i) + " ok, framebuffer " + std::to_string(probe));
        } catch (const std::exception& e) {
          Log("target " + std::to_string(i) + " failed: " + e.what());
        }
      }
      const bool ok = bind(current, fbo);
      Log("gles ready for kodi, framebuffer " + std::to_string(*fbo));
      return ok;
    } catch (const std::exception& e) {
      Log(std::string("make_current failed: ") + e.what());
      return false;
    }
  }

  bool present(unsigned int* fbo) {
    const char* step = "endDraw";
    try {
      targets[current]->endDraw();
      step = "present";
      glFinish();
      mediaSurface->presentBuffer(buffers[current], nullptr, targetProperties, 0, 0);
      free[current] = false;
      if (frames++ % 600 == 0)
        Log("kodi frame " + std::to_string(frames));
      current = (current + 1) % N;

      // Wait for the display to hand the next buffer back; rendering into a
      // buffer it still scans out is not allowed.
      step = "wait";
      std::unique_lock<std::mutex> lock(releases->mutex);
      auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(1);
      collectReleases();
      while (!free[current]) {
        if (releases->cv.wait_until(lock, deadline) == std::cv_status::timeout) {
          collectReleases();
          if (!free[current]) {
            Log("buffer " + std::to_string(current) + " not released in time");
            free[current] = true;
          }
          break;
        }
        collectReleases();
      }
      lock.unlock();
      step = "bind";
      return bind(current, fbo);
    } catch (const std::exception& e) {
      if (failures++ % 100 == 0)
        Log(std::string("present failed at ") + step + " (buffer " + std::to_string(current) +
            ", " + std::to_string(failures) + " failures): " + e.what());
      return false;
    }
  }

  void runKodi() {
    Dl_info info{};
    dladdr(reinterpret_cast<void*>(&KodiMainTrampoline), &info);
    std::string dir = info.dli_fname ? info.dli_fname : "";
    dir = dir.substr(0, dir.rfind('/') + 1);
    // Kodi's own copies of OpenSSL, SQLite, FFmpeg... must not interpose on
    // the system libraries in this process, so keep its symbols local. Its
    // shared dependencies sit next to it, outside the loader's search path.
    for (const char* dep : {"libshairplay.so"})
      dlopen((dir + dep).c_str(), RTLD_NOW | RTLD_LOCAL);
    void* kodi = dlopen((dir + "libkodi.so").c_str(), RTLD_NOW | RTLD_LOCAL);
    if (!kodi) {
      Log(std::string("dlopen libkodi.so failed: ") + dlerror());
      return;
    }
    auto kodiMain = reinterpret_cast<KodiMainFn>(dlsym(kodi, "kodi_vega_main"));
    if (!kodiMain) {
      Log("kodi_vega_main not found");
      return;
    }
    host.ctx = this;
    host.width = W;
    host.height = H;
    host.make_current = [](void* c, unsigned int* fbo) { return static_cast<Renderer*>(c)->makeCurrent(fbo); };
    host.present = [](void* c, unsigned int* fbo) { return static_cast<Renderer*>(c)->present(fbo); };
    host.audio_open = [](void* c, int rate, int ch, int* frames) { return static_cast<Renderer*>(c)->audio.open(rate, ch, frames); };
    host.audio_write = [](void* c, const void* d, int n) { return static_cast<Renderer*>(c)->audio.write(d, n); };
    host.audio_delay_ms = [](void* c) { return static_cast<Renderer*>(c)->audio.delayMs(); };
    host.audio_drain = [](void* c) { static_cast<Renderer*>(c)->audio.drain(); };
    host.audio_close = [](void* c) { static_cast<Renderer*>(c)->audio.close(); };
    // Kodi logs to stdout (console log target); copy it into the device log.
    int pipeFds[2];
    if (pipe(pipeFds) == 0) {
      dup2(pipeFds[1], STDOUT_FILENO);
      dup2(pipeFds[1], STDERR_FILENO);
      setvbuf(stdout, nullptr, _IOLBF, 0);
      std::thread([fd = pipeFds[0]] {
        std::string line;
        char buf[1024];
        ssize_t n;
        while ((n = read(fd, buf, sizeof(buf))) > 0) {
          line.append(buf, static_cast<size_t>(n));
          size_t pos;
          while ((pos = line.find('\n')) != std::string::npos) {
            Log("[kodi] " + line.substr(0, pos));
            line.erase(0, pos + 1);
          }
        }
      }).detach();
    }
    Log("starting kodi");
    const int status = kodiMain(&host, "/pkg/assets/raw/kodi", "/data", "/tmp");
    Log("kodi exited with " + std::to_string(status));
  }

  static void KodiMainTrampoline() {}
};

Renderer g_renderer;

struct SurfaceListener : apmf::ApmfBase<SurfaceListener, kv::ISurfaceViewListener> {
  void onSurfaceCreated(apmf::View<kv::ISurfaceView> view) {
    Log("surface created");
    try {
      auto provider = view.TryQueryInterface<kv::IKeplerMediaSurfaceProvider>();
      if (!provider) {
        Log("no media surface provider");
        return;
      }
      std::lock_guard<std::mutex> lock(g_renderer.mutex);
      g_renderer.mediaSurface = provider->getMediaSurface();
      Log(std::string("media surface ") + (g_renderer.mediaSurface ? "ok" : "null"));
      g_renderer.maybeStart();
    } catch (const std::exception& e) {
      Log(std::string("onSurfaceCreated failed: ") + e.what());
    }
  }
  void onSurfaceUpdated(apmf::View<kv::ISurfaceView>) { Log("surface updated"); }
  void onSurfaceDestroyed(apmf::View<kv::ISurfaceView>) { Log("surface destroyed"); }
};

struct KodiSurfaceViewManager
    : apmf::ApmfBase<KodiSurfaceViewManager, kreact::IViewManager, kreact::IPropsDelegate, kreact::ILayoutDelegate> {
  apmf::Ptr<kv::IView> makeView() {
    auto viewModule = apmf::GetProcessObject()->getComponent("/com.amazon.kepler.uitoolkit.view").TryQueryInterface<kv::IViewModule>();
    listener_ = apmf::Ptr<SurfaceListener>::Make();
    auto view = viewModule->makeMediaSurfaceView(listener_);
    Log("makeView");
    return view;
  }

  void updateProps(apmf::View<kv::IView>, apmf::View<kreact::IJsObject> props) {
    std::lock_guard<std::mutex> lock(g_renderer.mutex);
    for (auto const& key : props->getAllKeys()) {
      if (key == "componentId")
        g_renderer.componentId = std::string(props->getString("componentId"));
      else if (key == "packageId")
        g_renderer.packageId = std::string(props->getString("packageId"));
      else if (key == "instanceId")
        g_renderer.instanceId = std::string(props->getString("instanceId"));
    }
    Log("props instance=" + g_renderer.instanceId);
    g_renderer.maybeStart();
  }

  apmf::Ptr<kreact::IPropsRegistry> registerProps(apmf::View<kreact::IPropsRegistryBuilder> builder) {
    builder->stringPropWithDefault("componentId", "");
    builder->stringPropWithDefault("packageId", "");
    builder->stringPropWithDefault("instanceId", "");
    return builder->build();
  }

  void updateLayout(apmf::View<kv::IView> view, apmf::View<kreact::ILayout> layout) {
    auto size = layout->getContentFrame()->getSize();
    view->setSize(size);
    Log("layout " + std::to_string(size.width) + "x" + std::to_string(size.height));
  }

  apmf::Ptr<SurfaceListener> listener_;
};

struct ViewManagerFactory : apmf::ApmfBase<ViewManagerFactory, kreact::IViewManagerFactory> {
  apmf::Ptr<kreact::IViewManager> makeViewManager(apmf::StringView name) {
    if (name == "KodiSurfaceView")
      return apmf::Ptr<KodiSurfaceViewManager>::Make();
    throw apmf::InvalidArgumentError("Cannot make UI component");
  }
};

} // namespace
} // namespace kodi_ui

APMF_COMPONENT("/tv.kodi.vega.ui", kodi_ui::ViewManagerFactory);
