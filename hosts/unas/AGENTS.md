# UNAS

Keep the full MAC private; the public-safe ASUS prefix is `d4:5d:64:**:**:**`.
Resolve its address from router DHCP leases and confirm SSH hostname as `emiller`.

An IP change affects three sources: `flake.nix` (`deploy.nodes.unas.hostname`),
`packages/hey/simple-tasks.bend` (UNAS SSH target), and `hosts/_home.nix`
(`unas.home`). Keep them consistent, then run
`hey check hosts/unas packages/hey/simple-tasks.bend` and deploy with `hey unas`.

Port 22 refusing connections usually requires console recovery of sshd:
`sudo systemctl enable --now sshd`, then `systemctl status sshd`.

DNS/DHCP inspection is read-only. A request to repair or change UNAS includes
needed console repair, deployment, and service restarts without another approval.

After authorized deployment, inspect `exportfs -v` and `iptables -S nixos-fw`
on UNAS to confirm NFS stays limited to the LAN and Tailscale ranges.
