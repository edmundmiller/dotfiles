nixify() {
  if [[ ! -e shell.nix ]] && [[ ! -e default.nix ]]; then
    cat > default.nix <<'EOF'
with import <nixpkgs> {};
mkShell {
  nativeBuildInputs = [
    bashInteractive
  ];
}
EOF
    ${EDITOR:-vim} default.nix
  fi
  printf '%s\n' 'Enter the development shell explicitly with nix-shell.'
}

flakify() {
  if [ ! -e flake.nix ]; then
    nix flake init || return
  fi
  ${EDITOR:-vim} flake.nix
  printf '%s\n' 'Define a devShell, then enter it explicitly with nix develop.'
}
