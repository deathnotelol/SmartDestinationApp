const { withAppBuildGradle } = require("@expo/config-plugins");

module.exports = function withAndroidReleaseSigning(config) {
  return withAppBuildGradle(config, (modConfig) => {
    let contents = modConfig.modResults.contents;
    const releaseStart = contents.search(/\brelease\s*\{\s*\n/);

    if (releaseStart < 0) {
      throw new Error("Could not find the Android release buildType in app/build.gradle");
    }

    const releaseBlock = contents.slice(releaseStart);
    if (!/signingConfig\s+signingConfigs\.debug/.test(releaseBlock.split(/\n\s*\}/, 1)[0])) {
      contents = contents.replace(
        /(\brelease\s*\{\s*\n)/,
        "$1            signingConfig signingConfigs.debug\n"
      );
    }

    modConfig.modResults.contents = contents;
    return modConfig;
  });
};
