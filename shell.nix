{ pkgs ? import <nixpkgs> {} }:

pkgs.mkShell {
  buildInputs = with pkgs; [
    python3
    python3Packages.pip

    # Bibliothèque système requise par pyaudio (capture microphone)
    portaudio

    # Bibliothèques audio pour pygame (lecture MP3)
    alsa-lib
    SDL2
    SDL2_mixer

    # Dépendances de pygame/SDL2_mixer
    glib
    stdenv.cc.cc.lib  # libstdc++.so.6
  ];

  shellHook = ''
    # Exposer toutes les bibliothèques système pour pygame et pyaudio
    export LD_LIBRARY_PATH="${pkgs.portaudio}/lib:${pkgs.alsa-lib}/lib:${pkgs.glib.out}/lib:${pkgs.SDL2}/lib:${pkgs.SDL2_mixer}/lib:${pkgs.stdenv.cc.cc.lib}/lib:$LD_LIBRARY_PATH"

    # Création de l'environnement virtuel si inexistant
    if [ ! -d .venv ]; then
      echo ">>> Creation de l'environnement virtuel..."
      python -m venv .venv
    fi

    source .venv/bin/activate

    # Synchronise les dépendances si requirements.txt a changé depuis la dernière install
    if [ requirements.txt -nt .venv/.last_install ]; then
      echo ">>> Installation des dependances Python..."
      pip install -r requirements.txt
      touch .venv/.last_install
    fi

    echo ">>> Environnement pret. Lancez : python podcast.py"
  '';
}
