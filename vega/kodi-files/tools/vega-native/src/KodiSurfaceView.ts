// @ts-ignore
import register from '@amazon-devices/react-native-kepler/Libraries/Utilities/registerGeneratedViewConfig';
import type {HostComponent, ViewProps} from 'react-native';

export interface KodiSurfaceViewProps extends ViewProps {
  componentId: string;
  packageId: string;
  instanceId: string;
}

const NAME = 'KodiSurfaceView';
register(NAME, {
  uiViewClassName: NAME,
  validAttributes: {componentId: true, packageId: true, instanceId: true},
});

export default NAME as unknown as HostComponent<KodiSurfaceViewProps>;
