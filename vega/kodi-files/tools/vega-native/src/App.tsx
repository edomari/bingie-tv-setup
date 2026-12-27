import React, {useEffect, useMemo} from 'react';
import {BackHandler, StyleSheet, View} from 'react-native';
import * as Kepler from '@amazon-devices/react-native-kepler';
import KodiServer from '@kodi/vega-server';
import KodiSurfaceView from './KodiSurfaceView';

const {useKeplerAppStateManager, useTVEventHandler} = Kepler;
// Not in every Vega OS version's React Native (nor in its type declarations).
const useKeyEventHandler: (handler: (event: any) => void) => void =
  (Kepler as any).useKeyEventHandler ?? (() => undefined);

// useTVEventHandler does not report these; the names are WinEventsVega.cpp's.
const VOLUME_KEYS: Record<string, string> = {
  VOLUMEUP: 'volume_up',
  VOLUMEDOWN: 'volume_down',
  MUTE: 'mute',
};
const VOLUME_NAMES = Object.values(VOLUME_KEYS);

export const App = () => {
  const appState = useKeplerAppStateManager();
  const instanceId = useMemo(() => String(appState.getComponentInstance().id), [appState]);

  // Remote buttons reach React Native; pass them on to Kodi.
  useTVEventHandler((event: any) => {
    if (event?.eventType && event.eventType !== 'back' && !VOLUME_NAMES.includes(event.eventType)) {
      KodiServer.key(event.eventType, event.eventKeyAction !== 1);
    }
  });

  // Kodi's own volume: the only one there is on a screen the remote cannot control.
  useKeyEventHandler((event: any) => {
    const name = VOLUME_KEYS[event?.key];
    if (name) {
      KodiServer.key(name, event.action !== 'UP');
    }
  });

  // Kodi pauses and closes its audio output while another app is in front.
  useEffect(() => {
    const sub = appState.addAppStateListener('change', (state: any) => {
      if (state === 'background') {
        KodiServer.key('app_background', true);
      } else if (state === 'active') {
        KodiServer.key('app_foreground', true);
      }
    });
    return () => sub.remove();
  }, [appState]);

  // Back belongs to Kodi, which exits from its power menu.
  useEffect(() => {
    const sub = BackHandler.addEventListener('hardwareBackPress', () => {
      KodiServer.key('back', true);
      KodiServer.key('back', false);
      return true;
    });
    return () => sub.remove();
  }, []);

  return (
    <View style={styles.root}>
      <KodiSurfaceView
        style={styles.fill}
        componentId="tv.kodi.vega.main"
        packageId="tv.kodi.vega"
        instanceId={instanceId}
      />
    </View>
  );
};

const styles = StyleSheet.create({
  root: {flex: 1, backgroundColor: 'transparent'},
  fill: {position: 'absolute', left: 0, top: 0, width: '100%', height: '100%'},
});
