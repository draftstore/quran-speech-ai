from huggingface_hub import HfApi


def main() -> None:
    api = HfApi()
    username = api.whoami()["name"]
    repo_id = f"{username}/quran-speech-ai-benchmarks"
    api.upload_folder(
        folder_path="data/tier2_learner",
        path_in_repo="tier2_learner",
        repo_id=repo_id,
        repo_type="dataset",
    )
    print(f"Synced -> https://huggingface.co/datasets/{repo_id}/tree/main/tier2_learner")


if __name__ == "__main__":
    main()
