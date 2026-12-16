{
  lib,
  rustPlatform,
  fetchFromGitHub,
}:

# Sign-ins and passwords live in the system keyring (Keychain on macOS);
# ~/.config/calinator/config.toml is rewritten by the app, so it stays unmanaged.
rustPlatform.buildRustPackage rec {
  pname = "calinator";
  version = "0.2.7";

  src = fetchFromGitHub {
    owner = "smanookian";
    repo = "calinator";
    rev = "v${version}";
    hash = "sha256-1qGkz3dbdgnG5BLGC8EJreC/8MScuYhClEdppzEGdko=";
  };

  cargoHash = "sha256-6VgF8As3a13Y+VVVrnOYDgAsNq/DjbJmLTMHYHsGP08=";

  cargoBuildFlags = [
    "-p"
    "calinator"
  ];
  cargoTestFlags = [ "--workspace" ];

  # Cargo.toml enables rusqlite's bundled SQLite.
  dontCargoUseSystemLibs = true;

  postInstall = ''
    install -Dm644 LICENSE "$out/share/licenses/calinator/LICENSE"
    install -Dm644 README.md "$out/share/doc/calinator/README.md"
  '';

  meta = {
    description = "Terminal calendar with two-way sync for Google, Outlook, iCloud and CalDAV";
    homepage = "https://github.com/smanookian/calinator";
    changelog = "https://github.com/smanookian/calinator/blob/v${version}/CHANGELOG.md";
    license = lib.licenses.mit;
    mainProgram = "calinator";
    platforms = lib.platforms.unix;
  };
}
