{
  lib,
  buildGoModule,
  fetchFromGitHub,
}:
buildGoModule {
  pname = "rexd";
  version = "0-unstable-2026-12-11";
  src = fetchFromGitHub {
    owner = "tornikegomareli";
    repo = "rexd";
    rev = "f5a20cd1f5d13d2f58f9948008e8f300c73ce5ad";
    hash = "sha256-c+GPIlTF0tIfXMJ0Ojgl9wQ7/RVwal+DkbS4LYPFL3Q=";
  };
  vendorHash = "sha256-pbA/AlBz3cQYRTMnQ/qBPcinYOKokrBLNhkbRTq54gE=";
  subPackages = [ "cmd/rexd" ];
  meta = {
    description = "Rex plugin manager";
    homepage = "https://github.com/tornikegomareli/rexd";
    license = lib.licenses.mit;
    platforms = lib.platforms.unix;
  };
}
