CHESS VIDEO STUDIO — INTERFACE GRAPHIQUE (V3)

Installation Windows :
1. Extraire chess_gui.py et Lancer_Chess_Studio.bat dans le dossier du projet existant,
   à côté de run_chess.py (V3) et generate_video_sounds.py (V3).
2. Conserver stockfish.exe, sounds/, videos/ et les fichiers JSON existants.
3. Double-cliquer Lancer_Chess_Studio.bat ou lancer python chess_gui.py.

Aucune bibliothèque supplémentaire si Python comprend Tkinter (inclus dans
l'installation Windows standard) et si les dépendances de V3 sont installées.
Pour vérifier Tkinter : python -m tkinter

Recherche : la date locale d'aujourd'hui est détectée automatiquement.
Nom adverse : nom partiel ou complet ; le champ mois facultatif limite la
recherche. Effacer ce champ pour chercher dans toutes les archives.
Date exacte : AAAA-MM-JJ. Année et mois : AAAA-MM.
Dernière recherche : résultats sauvegardés, sans requête réseau.
Résultat : filtre les parties trouvées par victoire, défaite ou nulle.
Cliquer une ligne puis Analyser + générer MP4. Stockfish analyse uniquement
cette partie et le générateur V3 conserve les badges, les sons et l'orientation.
Les étapes Stockfish et rendu vidéo sont visibles dans la barre de progression
(pondération indicative) et dans le journal.
Historique : liste des exports précédents ; sélectionner puis ouvrir une vidéo.
Les anciens MP4 non associés à un identifiant exact sont affichés séparément
comme anciens exports. Les nouveaux exports ont des noms uniques.

Les requêtes portent sur les parties terminées disponibles dans Chess.com API.
Ne pas lancer simultanément le terminal V3 et l'interface sur le même projet.
Les deux scripts V3 existants ne sont pas modifiés par cette mise à jour.
Tests : syntaxe, démarrage Tkinter, 4 modes de recherche, filtre, cache,
progression, historique et noms uniques avec API et générateur simulés.
Le rendu réel et la connexion réelle restent à tester sous Windows.
