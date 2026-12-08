module.exports = {
  dependency: {
    platforms: {
      kepler: {
        autolink: {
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
