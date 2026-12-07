# Gold Indusense suivi par DVC

`gold.parquet` est le snapshot canonique non splitté. Git doit suivre `gold.parquet.dvc`, ce README et le code de génération ; DVC conserve les octets du Parquet.

Commandes locales utiles depuis la racine du dépôt :

```powershell
.\.venv\Scripts\python.exe -m indusense.gold
.\.venv\Scripts\dvc.exe add data\gold\gold.parquet
.\.venv\Scripts\dvc.exe push
.\.venv\Scripts\dvc.exe status -c
```

La réserve `gold_local_store` se trouve dans `.dvc-storage/`, ignoré par Git. Elle démontre le versionnement local mais ne protège pas contre une panne du disque. Aucun commit ou tag Git n'est créé automatiquement par le pipeline.
