import type {KeplerTurboModule} from '@amazon-devices/keplerscript-turbomodule-api';
import {TurboModuleRegistry} from '@amazon-devices/keplerscript-turbomodule-api';

export interface KodiServer extends KeplerTurboModule {
  // Forwards a remote button (React Native TV event type) to Kodi.
  key: (name: string, down: boolean) => void;
}

export default TurboModuleRegistry.getEnforcing<KodiServer>('KodiServer');
