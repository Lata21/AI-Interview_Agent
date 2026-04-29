# SenseVoice and this repository

The [`SenseVoice/`](../SenseVoice/) directory in this repository is based on [FunAudioLLM/SenseVoice](https://github.com/FunAudioLLM/SenseVoice), with modifications and local changes to run the **HTTP transcription service** (`api.py`).

## Files still needed to run `api.py`

- `api.py`, `model.py`, `requirements.txt`
- `utils/` (dependency of `model.py`)
- `LICENSE`, README (copyright notice and upstream description)

Deleted: official demo, WebUI, export scripts, Docker, DeepSpeed configuration, fine-tuning example data, GitHub Issue templates, etc. (irrelevant to current "standalone ASR service").

If you currently use `git clone` to pull into `SenseVoice/`, **it will come with a nested `.git`**. The main repository has two common approaches, choose one.

### Approach A: Submit as regular directory (recommended: you have modified `api.py`)

1. **Backup** `SenseVoice/api.py` etc. elsewhere (optional).
2. If `SenseVoice` is still from `git clone`, it will have a nested directory **`SenseVoice\.git`**, which needs to be deleted first so the main repository can track the files inside:

   ```powershell
   Remove-Item -Recurse -Force .\SenseVoice\.git
   ```

   If PowerShell reports **cannot find path `.git`**, it means the nested repository has been deleted or was never cloned (e.g., copied directory), **just skip this step**.

3. In the main repository root directory:

   ```powershell
   git add SenseVoice
   git commit -m "Add trimmed SenseVoice service (api + local patches)"
   ```

After upstream updates, you need to manually compare with the [official repository](https://github.com/FunAudioLLM/SenseVoice) and merge, preserving your modifications to `api.py`.

### Approach B: Git submodule (easier to sync upstream, local changes need separate handling)

```powershell
git submodule add https://github.com/FunAudioLLM/SenseVoice.git SenseVoice
git submodule update --init --recursive
```

The submodule tracks **official commits**; your modifications to `api.py` will be overwritten by `git submodule update`, unless:

- Maintain your own **Fork** and point the submodule to the Fork; or
- Use **subtree** / **patch files** to manage differences.

If you care more about "less maintenance, can `git pull` upstream", use submodule + Fork; if you care more about "self-contained repository, changes can be committed directly", use **Approach A**.

## Integration with main application (Agent)

The main project **defaults** to `STT_BACKEND=sensevoice_http`, posting recordings **as-is** to SenseVoice's `POST /api/v1/asr` (need to configure `SENSEVOICE_BASE_URL` in `.env`). Language is passed with each transcription request based on the current frontend interface language (`zh`/`en`), **no longer** using the `SENSEVOICE_LANG` environment variable. See root directory `README.md` and `.env.example` for details.

## Model and cache

Models are downloaded from ModelScope; cache can be moved to non-C drive via environment variable (see comments at top of `SenseVoice/api.py` and `MODELSCOPE_CACHE`).

## Local test audio files

Please do not commit personal recordings to the repository. `SenseVoice/.gitignore` already ignores common test audio extensions; if you have other naming, you can add rules yourself.
