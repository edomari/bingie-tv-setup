import React, {useEffect, useMemo} from 'react';
import {BackHandler, StyleSheet, View} from 'react-native';
import {useKeplerAppStateManager, useTVEventHandler} from '@amazon-devices/react-native-kepler';
import KodiServer from '@kodi/vega-server';
import KodiSurfaceView from './KodiSurfaceView';

export const App = () => {
  const appState = useKeplerAppStateManager();
  const instanceId = useMemo(() => String(appState.getComponentInstance().id), [appState]);

  // Remote buttons reach React Native; pass them on to Kodi.
  useTVEventHandler((event: any) => {
    if (event?.eventType && event.eventType !== 'back') {
      KodiServer.key(event.eventType, event.eventKeyAction !== 1);
    }
  });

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
