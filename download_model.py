from huggingface_hub import hf_hub_download
from huggingface_hub import login

# Log in to Hugging Face Hub (you can get your token from https://huggingface.co/settings/tokens)
login(token="")
print("Logged in successfully!")
# download the GGUF model
hf_hub_download(
    repo_id="microsoft/Phi-3-mini-4k-instruct-gguf",
    filename="Phi-3-mini-4k-instruct-q4.gguf",
    local_dir="./model"
)
print("Download complete! File is in ./model")