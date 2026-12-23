{ stdenvNoCC, fetchurl }:
let
  speaker = fetchurl {
    name = "speaker.onnx";
    url = "https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx";
    hash = "sha256-U8qyC6jy6y9uLYnswY6I7zIiFpthtEGcvBNmZ0SkV0s=";
  };
  silero = fetchurl {
    name = "silero.onnx";
    url = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx";
    hash = "sha256-niRJ4Qh0ltjUyrqQfyPgvT942R+lUkebucI6wJy7H9Y=";
  };
  sherpa =
    name: hash:
    fetchurl {
      url = "https://registry.npmjs.org/${name}/-/${name}-1.13.3.tgz";
      inherit hash;
    };
  js = sherpa "sherpa-onnx-node" "sha256-sdZAMTVfj9jXr5XagXwu2y9Zflmf8JgdMs55szMx8bI=";
  native = sherpa "sherpa-onnx-darwin-arm64" "sha256-Z2tWyCMnP0Kpy4sFoXonBgXHIFInpaYgaOuA7VTusso=";
in
stdenvNoCC.mkDerivation {
  pname = "rex-voice";
  version = "2.0.0";
  dontUnpack = true;
  __noChroot = true;
  preferLocalBuild = true;
  allowSubstitutes = false;
  buildPhase = ''
    export CLANG_MODULE_CACHE_PATH="$TMPDIR/clang-module-cache"
    export SWIFT_MODULECACHE_PATH="$TMPDIR/swift-module-cache"
    /usr/bin/xcrun swiftc -parse-as-library -O ${./RexVoice.swift} ${./Enrollment.swift} -o RexVoice
  '';
  installPhase = ''
    app="$out/Applications/Rex Voice.app/Contents"
    install -Dm755 RexVoice "$app/MacOS/RexVoice"
    install -Dm644 ${./Info.plist} "$app/Info.plist"
    runtime="$out/share/rex-voice"
    mkdir -p "$runtime/node_modules/"{sherpa-onnx-node,sherpa-onnx-darwin-arm64}
    tar -xzf ${js} -C "$runtime/node_modules/sherpa-onnx-node" --strip-components=1
    tar -xzf ${native} -C "$runtime/node_modules/sherpa-onnx-darwin-arm64" --strip-components=1
    ln -s ${speaker} "$runtime/speaker.onnx"
    ln -s ${silero} "$runtime/silero.onnx"
    cp ${./listener.mjs} "$runtime/listener.mjs"
    cp ${./commands.mjs} "$runtime/commands.mjs"
    cp ${./speaker.mjs} "$runtime/speaker.mjs"
    /usr/bin/codesign --force --sign - "$out/Applications/Rex Voice.app"
  '';
  meta.platforms = [ "aarch64-darwin" ];
}
