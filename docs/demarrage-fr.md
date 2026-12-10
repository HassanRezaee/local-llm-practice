# IA locale · Therapist in the Loop — démarrage

Cet espace éducatif exécute un modèle de langage sur votre ordinateur, sans compte auprès d'un fournisseur d'IA infonuagique. Utilisez exclusivement du contenu public, générique ou fictif. N'entrez aucun renseignement relatif à un client, aucune note clinique, ni transcription. Le traitement local ne garantit pas la confidentialité. Consultez les [limites de l'application](../SECURITY.md) et la [politique de confidentialité du site TIL](https://therapistintheloop.org/privacy?lang=fr).

1. Installez [Python 3.10 ou une version plus récente](https://www.python.org/downloads/) et [Ollama](https://ollama.com/download) à partir de leurs sites officiels. Ouvrez Ollama une fois. Extrayez le fichier ZIP dans Téléchargements. Ouvrez `START_HERE.html` pour le guide illustré en anglais, même avant d'installer les programmes.
2. Sur Mac, appuyez sur Commande + Espace, tapez Terminal, puis Retour. Collez les commandes avec Commande + V et appuyez sur Retour. Sur Windows, appuyez sur la touche Windows, tapez Windows PowerShell et appuyez sur Entrée. Collez avec Ctrl + V (ou clic droit), puis Entrée. N'utilisez pas le mode administrateur.
3. Vérifiez votre espace disque et votre mémoire. Les commandes suivantes supposent que le dossier extrait s'appelle `local-llm-practice` et se trouve directement dans Downloads (le chemin réel peut différer). Utilisez le chemin exact de `run.py` si vous avez extrait ailleurs.

**Mac**

```bash
python3 "$HOME/Downloads/local-llm-practice/run.py" doctor
```

**Windows**

```powershell
py -3 "$HOME\Downloads\local-llm-practice\run.py" doctor
```

4. Prévoyez l’espace nécessaire pour Python et Ollama en plus du modèle. Sous Windows, Ollama indique au moins 4 Go pour son installation. Avant une installation complète, visez au moins 8 Go libres pour le petit modèle. Une fois les programmes installés, vérifiez de nouveau l’espace libre sur le disque du modèle. Le modèle de départ `qwen3:1.7b` nécessite un téléchargement d'environ 1,4 Go. Nous recommandons au moins 3 Go d'espace libre avant le téléchargement et 8 Gio de mémoire comme point de départ, sans garantie. Le modèle est conservé dans le dossier local d'Ollama, et non sur le site TIL ou OneClick. Le modèle déjà installé est réutilisé. Ouvrez le guide interactif (`setup`) en ajoutant cette option à la commande Python suivie du chemin de `run.py`.
5. Fermez toute session active de l'application avec Ctrl+C. Téléchargez avec la commande `pull --model qwen3:1.7b` pendant que vous êtes connecté à Internet. Ensuite, désactivez le Wi-Fi et débranchez les autres connexions réseau. Exécutez `verify --model qwen3:1.7b` pour obtenir une réponse réelle à un exemple fictif et les mesures techniques. Aucun résultat de démonstration n'est substitué en cas d'échec.

**Mac** (une commande à la fois)

```bash
python3 "$HOME/Downloads/local-llm-practice/run.py" pull --model qwen3:1.7b
python3 "$HOME/Downloads/local-llm-practice/run.py" verify --model qwen3:1.7b
python3 "$HOME/Downloads/local-llm-practice/run.py" --model qwen3:1.7b
```

**Windows** (une commande à la fois)

```powershell
py -3 "$HOME\Downloads\local-llm-practice\run.py" pull --model qwen3:1.7b
py -3 "$HOME\Downloads\local-llm-practice\run.py" verify --model qwen3:1.7b
py -3 "$HOME\Downloads\local-llm-practice\run.py" --model qwen3:1.7b
```

6. Fermez la page de configuration (Ctrl+C dans sa fenêtre de commande) avant de lancer le clavardage. Gardez la fenêtre de commande ouverte. Dans votre navigateur, ouvrez l'adresse locale affichée (`http://127.0.0.1:8766`). Choisissez un exemple fictif, puis demandez une modification (« Rends le message plus court »). Le modèle reçoit les échanges récents dans la limite de son contexte. Au premier démarrage du clavardage, la conservation dans le navigateur est présélectionnée, mais aucun nouvel historique n'est enregistré avant votre choix. Vous pouvez choisir un dossier local privé non synchronisé (copie supplémentaire non chiffrée), le navigateur seulement ou la session seulement. Settings permet de modifier ce choix; une permission de dossier peut devoir être renouvelée. Les menus des conversations permettent de les renommer, de les exporter ou de les supprimer. Les copies externes demeurent sur le disque lorsque vous désactivez la conservation. Les échanges plus anciens peuvent être omis. Utilisez New chat pour ouvrir un nouvel échange ou supprimez l'historique dans Settings; cela ne constitue pas un effacement sécurisé. Pour arrêter l'application, retournez dans la fenêtre de commande et appuyez sur Ctrl+C.

Un test d'inférence réel avec des données fictives a été effectué sur Mac avec `qwen3:1.7b`; Windows reste à tester. Les illustrations de Terminal et PowerShell sont des exemples pédagogiques, pas des captures prises sur ces systèmes. L'interface demeure en anglais dans cette version. Voir le [rapport de vérification](verification.md).
