import React, {useCallback, useEffect, useMemo, useRef, useState} from 'react';
import {BackHandler, StyleSheet, Text, View} from 'react-native';
import {useTVEventHandler} from '@amazon-devices/react-native-kepler';
import {WebView} from '@amazon-devices/webview';
import KodiServer from '@kodi/vega-server';

// The Kodi WASM build, staged into assets/raw/kodi by the package_vega target.
const KODI_ROOT = '/pkg/assets/raw/kodi';
// Kodi's settings and library live in IndexedDB for this origin, so the port
// must never change.
const KODI_PORT = 48765;
// A WebView cannot load file:// pages that load further files, and
// SharedArrayBuffer needs a secure, cross-origin isolated page: localhost
// served with COOP/COEP headers is both.
const KODI_URL = `http://127.0.0.1:${KODI_PORT}/index.html`;

// Remote buttons as the DOM keys Kodi's wasm input layer understands
// (xbmc/windowing/wasm/WinEventsWasm.cpp). Media buttons use Kodi's default
// keyboard bindings.
const REMOTE_KEYS: Record<string, {key: string; keyCode: number}> = {
  up: {key: 'ArrowUp', keyCode: 38},
  down: {key: 'ArrowDown', keyCode: 40},
  left: {key: 'ArrowLeft', keyCode: 37},
  right: {key: 'ArrowRight', keyCode: 39},
  select: {key: 'Enter', keyCode: 13},
  back: {key: 'Back', keyCode: 10009},
  menu: {key: 'c', keyCode: 67},
  playpause: {key: ' ', keyCode: 32},
  rewind: {key: 'r', keyCode: 82},
  skip_backward: {key: 'r', keyCode: 82},
  fastforward: {key: 'f', keyCode: 70},
  forward: {key: 'f', keyCode: 70},
  skip_forward: {key: 'f', keyCode: 70},
};

// Installed in the page: dispatches keys forwarded from the remote unless the
// WebView already delivers real key events, so no key arrives twice.
const KEY_BRIDGE = `(function () {
  if (window.__kodiVegaKey) return;
  window.__kodiVegaNativeKeys = false;
  window.addEventListener('keydown', function (e) {
    if (e.isTrusted) window.__kodiVegaNativeKeys = true;
  }, true);
  window.__kodiVegaKey = function (type, key, keyCode) {
    if (window.__kodiVegaNativeKeys) return;
    var e = new KeyboardEvent(type, {key: key, bubbles: true, cancelable: true});
    Object.defineProperty(e, 'keyCode', {get: function () { return keyCode; }});
    Object.defineProperty(e, 'which', {get: function () { return keyCode; }});
    window.dispatchEvent(e);
  };
})(); true;`;

// Installed before the page's own scripts: forwards the page's console and
// uncaught errors to the app, whose console goes to the device log
// (`loggingctl log`), since the WebView's own console is not logged there.
const CONSOLE_BRIDGE = `(function () {
  if (window.__kodiVegaConsole || !window.ReactNativeWebView) return;
  window.__kodiVegaConsole = true;
  function post(level, args) {
    try {
      var text = Array.prototype.map.call(args, function (a) {
        return typeof a === 'string' ? a : (a && a.stack) || JSON.stringify(a);
      }).join(' ');
      window.ReactNativeWebView.postMessage(JSON.stringify({level: level, text: text}));
    } catch (e) {}
  }
  ['log', 'info', 'warn', 'error'].forEach(function (level) {
    var orig = console[level];
    console[level] = function () { post(level, arguments); return orig.apply(console, arguments); };
  });
  window.addEventListener('error', function (e) {
    post('error', ['Uncaught: ' + e.message + ' at ' + e.filename + ':' + e.lineno]);
  });
  window.addEventListener('unhandledrejection', function (e) {
    post('error', ['Unhandled rejection: ' + ((e.reason && e.reason.stack) || e.reason)]);
  });
  var gl = null;
  try { gl = document.createElement('canvas').getContext('webgl2'); } catch (e) {}
  post('info', ['[kodi-vega] crossOriginIsolated=' + window.crossOriginIsolated +
    ' SharedArrayBuffer=' + (typeof SharedArrayBuffer) +
    ' WebAssembly=' + (typeof WebAssembly) + ' webgl2=' + !!gl +
    ' AudioWorklet=' + (typeof AudioWorkletNode)]);
})(); true;`;

const onPageMessage = (event: any) => {
  let msg: {level?: string; text?: string};
  try {
    msg = JSON.parse(event?.nativeEvent?.data ?? '');
  } catch {
    return;
  }
  const text = `[page] ${msg.text ?? ''}`;
  if (msg.level === 'error') {
    console.error(text);
  } else if (msg.level === 'warn') {
    console.warn(text);
  } else {
    console.log(text);
  }
};

export const App = () => {
  const webRef = useRef<any>(null);
  const source = useMemo(() => ({uri: KODI_URL}), []);
  const [serverError] = useState(() => KodiServer.start(KODI_ROOT, KODI_PORT));

  const sendKey = useCallback((name: string, released: boolean) => {
    const k = REMOTE_KEYS[name];
    if (!k || !webRef.current) {
      return;
    }
    const type = released ? 'keyup' : 'keydown';
    webRef.current.injectJavaScript(
      `window.__kodiVegaKey && window.__kodiVegaKey('${type}', ${JSON.stringify(k.key)}, ${k.keyCode}); true;`,
    );
  }, []);

  useTVEventHandler((event: any) => {
    if (event?.eventType && event.eventType !== 'back') {
      sendKey(event.eventType, event.eventKeyAction === 1);
    }
  });

  // Back belongs to Kodi; it opens the power menu on the Home window, from
  // which the user exits.
  useEffect(() => {
    const sub = BackHandler.addEventListener('hardwareBackPress', () => {
      sendKey('back', false);
      sendKey('back', true);
      return true;
    });
    return () => sub.remove();
  }, [sendKey]);

  if (serverError) {
    return (
      <View style={styles.root}>
        <Text style={styles.error}>Kodi could not start: {serverError}</Text>
      </View>
    );
  }

  return (
    <View style={styles.root}>
      <WebView
        ref={webRef}
        style={styles.root}
        source={source}
        javaScriptEnabled
        domStorageEnabled
        mediaPlaybackRequiresUserAction={false}
        allowsDefaultMediaControl={false}
        mixedContentMode="compatibility"
        injectedJavaScriptBeforeContentLoaded={CONSOLE_BRIDGE}
        onMessage={onPageMessage}
        onLoad={() => webRef.current?.injectJavaScript(KEY_BRIDGE)}
      />
    </View>
  );
};

const styles = StyleSheet.create({
  root: {flex: 1, backgroundColor: '#000'},
  error: {color: '#fff', fontSize: 28, margin: 60},
});
