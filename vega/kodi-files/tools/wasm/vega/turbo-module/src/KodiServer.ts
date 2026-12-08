import type {KeplerTurboModule} from '@amazon-devices/keplerscript-turbomodule-api';
import {TurboModuleRegistry} from '@amazon-devices/keplerscript-turbomodule-api';

export interface KodiServer extends KeplerTurboModule {
  // Serves root on http://127.0.0.1:port. Returns '' on success, otherwise
  // the error.
  start: (root: string, port: number) => string;
}

export default TurboModuleRegistry.getEnforcing<KodiServer>('KodiServer');
