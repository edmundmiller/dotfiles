{
  fetchFromGitHub,
  nodejs_24,
  runCommand,
}:
let
  extension = fetchFromGitHub {
    owner = "dmmulroy";
    repo = ".dotfiles";
    rev = "62bda01e7d4a16d0784814089ebb33d498340a69";
    hash = "sha256-Ihso1zgDLBZGJxiP8VABFp9HYchFFeX7zz8yVuWQbWM=";
  };
  # Match the extension's mpl dependency, expanding its short commit to a full pin.
  mpl = fetchFromGitHub {
    owner = "ivarvong";
    repo = "mpl";
    rev = "117503cc96a3a9ec583e90a97026b720c0699d5d";
    hash = "sha256-FIWXF0DD7s9qrHhWAARFwG0QHB1Arpxwk77Az2nObak=";
  };
in
# Upstream's extension is nested in a dotfiles workspace, not a standalone Git
# package. Keep its code unchanged and provide its zero-dependency mpl runtime.
runCommand "pi-mpl-0.1.0"
  {
    nativeBuildInputs = [ nodejs_24 ];
  }
  ''
    mkdir -p "$out/node_modules/mpl"
    cp ${extension}/home/.pi/agent/extensions/mpl/{package.json,index.ts,render.ts,replay.ts} "$out/"
    cp -r ${extension}/home/.pi/agent/extensions/mpl/styles "$out/"
    cp ${mpl}/{package.json,LICENSE,THIRD_PARTY_NOTICES.md} "$out/node_modules/mpl/"
    # The upstream browser build emits the same dependency-free ES modules used
    # by Node. Type declarations and build-time npm dependencies are not needed.
    node ${mpl}/scripts/build_browser.ts "$out/node_modules/mpl/dist/browser"

    node --input-type=module - "$out" <<'JS'
    import assert from 'node:assert/strict';
    const { renderChart } = await import(process.argv[2] + '/render.ts');
    const chart = renderChart({
      format: 'both',
      calls: [['bar', [['api', 'db'], [12, 31]]]],
    }, process.cwd() + '/charts');
    assert.equal(chart.width, 1440);
    assert.equal(chart.height, 840);
    assert.ok(chart.pngPath && chart.svgPath);
    assert.deepEqual([...chart.png.slice(0, 4)], [137, 80, 78, 71]);
    JS
  ''
