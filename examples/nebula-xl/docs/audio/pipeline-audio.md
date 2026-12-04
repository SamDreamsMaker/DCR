# Chaîne de production audio

- Les sons sont livrés en WAV 48 kHz 24 bits, puis convertis en Opus par l'outil `sndpack`.
- Niveau cible : -16 LUFS pour la musique, -12 LUFS pour les effets.
- Les banques audio sont chargées par arène ; budget mémoire de 180 Mo par arène.
- Nommage : `arene_categorie_nom_variation.wav`.
