{
  description = "Reproducible Blood 0.0.25 package and devShell for scc-blood";

  # Usage:
  #   nix develop
  #   nix develop --command <cmd> ...
  #   nix develop --ignore-environment --command <cmd> ...
  #
  # Native CPU builds inside Nix:
  #   Nix's cc-wrapper sets NIX_ENFORCE_NO_NATIVE=1 by default, which strips
  #   -march=native / -mtune=native during compilation/linking. Pass
  #   NIX_ENFORCE_NO_NATIVE=0 when invoking BLOOD_CPU=native builds:
  #     NIX_ENFORCE_NO_NATIVE=0 BLOOD_CPU=native blood build --release --opt 3 --lto full

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.11";

    # Upstream github:anomalyco/blood does not expose a flake.nix.
    # Consume github:grisetio/blood-nix (packaging the prebuilt official
    # blood 0.0.25 release tarball + sealed std-store with zero local compiler build).
    blood-nix = {
      url = "github:grisetio/blood-nix";
      inputs.nixpkgs.follows = "nixpkgs";
    };
  };

  outputs =
    {
      self,
      nixpkgs,
      blood-nix,
    }:
    let
      systems = [
        "x86_64-linux"
        "aarch64-linux"
      ];
      forAllSystems = f: nixpkgs.lib.genAttrs systems (system: f system);
    in
    {
      packages = forAllSystems (
        system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          blood = blood-nix.legacyPackages.${system}.blood_0_0_25;
          scc-blood = pkgs.stdenvNoCC.mkDerivation {
            pname = "scc-blood";
            version = "0.0.3";

            src = pkgs.lib.fileset.toSource {
              root = ./.;
              fileset = pkgs.lib.fileset.unions [
                ./package.blood
                ./src
              ];
            };

            nativeBuildInputs = [ blood ];
            dontConfigure = true;

            buildPhase = ''
              runHook preBuild
              export HOME="$TMPDIR"
              export XDG_CACHE_HOME="$TMPDIR/.cache"
              blood --db "$TMPDIR/blood-db" build --release --opt 3 --lto full -o scc-blood
              runHook postBuild
            '';

            installPhase = ''
              runHook preInstall
              install -Dm755 scc-blood "$out/bin/scc-blood"
              ln -s scc-blood "$out/bin/bscc"
              runHook postInstall
            '';

            meta = {
              description = "Experimental pure Blood 0.0.25 port of boyter/scc core counting engine and CLI";
              homepage = "https://github.com/pbellon/scc-blood";
              mainProgram = "scc-blood";
              platforms = systems;
            };
          };
        in
        {
          inherit scc-blood;
          default = scc-blood;
        }
      );

      apps = forAllSystems (system: {
        default = {
          type = "app";
          program = "${self.packages.${system}.default}/bin/scc-blood";
          meta = self.packages.${system}.default.meta;
        };
      });

      devShells = forAllSystems (
        system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          blood = blood-nix.legacyPackages.${system}.blood_0_0_25;
        in
        {
          default = pkgs.mkShell {
            name = "scc-blood-dev";

            # Avoid hidden cc-wrapper hardening flags (fortify3, stackprotector,
            # zerocallusedregs, etc.) skewing native builds/benchmarks or
            # warning under debug builds.
            hardeningDisable = [ "all" ];

            packages = [
              # Go toolchain (>= 1.26.4 required by ref/scc/go.mod; pkgs.go is 1.27.4)
              pkgs.go

              # Blood 0.0.25 toolchain (prebuilt release via blood-nix)
              blood

              # External benchmark comparator
              pkgs.tokei

              # Benchmarking, verification, and CLI utilities
              pkgs.hyperfine
              pkgs.time # GNU time (supports -v)
              pkgs.python3
              pkgs.jq
              pkgs.coreutils
              pkgs.binutils
              pkgs.which
              pkgs.git
              pkgs.ripgrep
            ];
          };
        }
      );
    };
}
