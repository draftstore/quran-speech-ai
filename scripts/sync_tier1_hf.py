from pathlib import Path
from huggingface_hub import HfApi


def main() -> None:
    api = HfApi()
    username = api.whoami()["name"]
    repo_id = f"{username}/quran-speech-ai-benchmarks"
    api.create_repo(repo_id=repo_id, repo_type="dataset", private=True, exist_ok=True)

    folder = Path("data/tier1_bengali_hujurs").resolve()
    api.upload_folder(
        folder_path=str(folder),
        path_in_repo="tier1_bengali_hujurs",
        repo_id=repo_id,
        repo_type="dataset",
        ignore_patterns=["inbox/*", "inbox/**"],
    )
    print(f"Synced -> https://huggingface.co/datasets/{repo_id}/tree/main/tier1_bengali_hujurs")


if __name__ == "__main__":
    main()
