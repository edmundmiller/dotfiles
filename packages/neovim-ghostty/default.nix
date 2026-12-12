{
  fetchFromGitHub,
  fetchurl,
  lib,
  neovim-unwrapped,
  path,
  runCommand,
  unzip,
  wrapNeovim,
}:
let
  # Match the version in Neovim's cmake.deps/deps.txt.
  ghostty =
    runCommand "libghostty-vt-1.1.0"
      {
        src = fetchurl {
          url = "https://release.files.ghostty.org/libghostty-vt/1.1.0/ghostty-vt-1.1.0.xcframework.zip";
          hash = "sha256-tfOLQ4sVKpgU7LF7l7gwPmGlZTNhMDT0SGr0OV3vI2o=";
        };
      }
      ''
        ${lib.getExe unzip} "$src" 'ghostty-vt.xcframework/macos-arm64_x86_64/*'
        cd ghostty-vt.xcframework/macos-arm64_x86_64
        mkdir -p "$out/lib"
        mv Headers "$out/include"
        mv libghostty-vt.a "$out/lib/"
      '';

  # Keep the bundled queries in sync with the grammars in cmake.deps/deps.txt.
  parsers = import (path + "/pkgs/by-name/ne/neovim-unwrapped/treesitter-parsers.nix") {
    inherit fetchurl;
  };
  markdown = fetchurl {
    url = "https://github.com/tree-sitter-grammars/tree-sitter-markdown/archive/v0.5.4.tar.gz";
    hash = "sha256:481ce2c1cce7b1130bc8455c186052bd0fa461f1ff488666994c6a3da7fca2ac";
  };
  unwrapped = neovim-unwrapped.override {
    treesitter-parsers = parsers // {
      c.src = fetchurl {
        url = "https://github.com/tree-sitter-grammars/tree-sitter-c/archive/v0.24.3.tar.gz";
        hash = "sha256:5dfc26299754bfec28fc91db880a16b32c67be28eef728222978b5ae923a00f7";
      };
      diff.src = fetchurl {
        url = "https://github.com/tree-sitter-grammars/tree-sitter-diff/archive/v0.2.0.tar.gz";
        hash = "sha256:6092f7fd11e186d96d3c130fdbe8d03cfc426ee9cc62cf4a2112571b1b0372e6";
      };
      markdown.src = markdown;
      markdown_inline.src = markdown;
      vimdoc.src = fetchurl {
        url = "https://github.com/neovim/tree-sitter-vimdoc/archive/v4.3.0.tar.gz";
        hash = "sha256:4c46119abf86fcb29bc66878eb9a37666a936589769bea2b76308cd2119dfaf5";
      };
    };
  };

  # Neovim #43184 adds terminal scrollback reflow. Drop this pin at 0.14.
  neovim = unwrapped.overrideAttrs (old: {
    version = "0.14.0-dev";
    src = fetchFromGitHub {
      owner = "neovim";
      repo = "neovim";
      rev = "c6486bec6d46df6e5af633a9c2818520abdf2627";
      hash = "sha256-1Z5b/BwYgizSMfiK6EojbQxTeGtPIyelX+dXPiaTlpw=";
    };
    buildInputs = old.buildInputs ++ [ ghostty ];
    meta = old.meta // {
      platforms = lib.platforms.darwin;
      changelog = "https://github.com/neovim/neovim/pull/43184";
    };
  });
in
wrapNeovim neovim { }
