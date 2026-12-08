module.exports = {
  dependency: {
    platforms: {
      kepler: {
        autolink: {
          KodiUI: {
            uiComponentName: '/tv.kodi.vega.ui',
            linkDynamic: true,
            provider: 'application',
            components: ['KodiSurfaceView'],
            turbomodules: [],
          },
          KodiServer: {
            libraryName: 'libKodiServer.so',
            linkDynamic: true,
            provider: 'application',
            components: [],
            turbomodules: ['KodiServer'],
          },
        },
      },
    },
  },
};
