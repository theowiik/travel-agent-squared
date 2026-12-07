# Plain tooling for analysis/report scripts (csv/json, charts). Use: nix-shell spec/env/shell.nix --run 'python3 ...'
{ pkgs ? import <nixpkgs> {} }:
pkgs.mkShell {
  packages = [
    (pkgs.python3.withPackages (ps: with ps; [ pandas matplotlib ]))
    pkgs.jq
  ];
}
