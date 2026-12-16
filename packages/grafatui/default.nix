# grafatui — Grafana-style Prometheus dashboards in the terminal (fedexist/grafatui)
{
  lib,
  stdenv,
  rustPlatform,
  fetchFromGitHub,
  installShellFiles,
}:

rustPlatform.buildRustPackage (finalAttrs: {
  pname = "grafatui";
  version = "0.1.19";

  src = fetchFromGitHub {
    owner = "fedexist";
    repo = "grafatui";
    tag = "v${finalAttrs.version}";
    hash = "sha256-MOEf9w6c6OOhbmsUytR/epmOKkSwkQcmM8kkZOZjMGA=";
  };

  cargoHash = "sha256-74N0pWdbjxsDqX9/yfI+RXqSATeuzPi0u2QqUaEqOH0=";

  nativeBuildInputs = [ installShellFiles ];

  postInstall = lib.optionalString (stdenv.buildPlatform.canExecute stdenv.hostPlatform) ''
    $out/bin/grafatui man > grafatui.1
    installManPage grafatui.1
    installShellCompletion --cmd grafatui \
      --bash <($out/bin/grafatui completions bash) \
      --zsh <($out/bin/grafatui completions zsh) \
      --fish <($out/bin/grafatui completions fish)
  '';

  meta = {
    description = "Grafana-like terminal UI for Prometheus dashboards";
    homepage = "https://github.com/fedexist/grafatui";
    changelog = "https://github.com/fedexist/grafatui/blob/v${finalAttrs.version}/CHANGELOG.md";
    license = lib.licenses.asl20;
    mainProgram = "grafatui";
    platforms = lib.platforms.unix;
  };
})
