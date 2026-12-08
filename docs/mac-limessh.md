# Connect from a Mac

Run `limessh` for a Windows shell or `limessh chat` for Glittering Inferno in your browser. The Mac reads the most recently shared session ID from your private GitHub repository and authenticates with the SSH key already enrolled in LimeSSH. Both commands require an active session on the default relay, uptermd.upterm.dev on port 22.

## Pair once

1. Sign in to GitHub CLI on both machines with the same account. On your Mac, create a private repository with `gh repo create limessh-sessions --private`. Sharing uses one repository Actions variable, `LIMESSH_SESSION`. The Windows account needs write access to variables and the Mac needs read access. Repository collaborators with sufficient access can read or change the address.
2. On the Mac, install Python 3 and GitHub CLI. From the LimeNow checkout, run `mkdir -p ~/.local/bin && install -m 755 tools/macos/limessh ~/.local/bin/limessh` and include `~/.local/bin` on your PATH.
3. In the Windows **LimeSSH Remote Access** desktop manager, press **M** once to pair the current GitHub account. On later GeForce NOW sessions, opening the manager publishes the active session address. Retry and Refresh in the open manager also publish the replacement address. Once it shows the sharing confirmation, run `limessh` or `limessh chat` on your Mac. To stop sharing on manager open, remove `I:\Apps\LimeNow\LimeSSH\mac-pairing.txt`.

## Browser chat

The optional chat command expects the Windows llama.cpp Vulkan runner in `I:\Apps\LimeNow\GlitteringInferno\runner`. The tested build is [b13077](https://github.com/ggml-org/llama.cpp/releases/tag/b13077), Windows Vulkan x64. The ZIP has SHA-256 `fa068c7ffe6c52a3f4b1ecc91e169078f4790a0b171666e8f9990bd6078386ee`. Copy `tools/Start-GlitteringInferno.ps1` to `I:\Apps\LimeNow\GlitteringInferno\chat.ps1`.

Exit any terminal chat using this model before starting the web server to release its GPU memory. The launcher reuses the 32.64 GB Q8_0 download in the Windows Downloads folder and resumes interrupted downloads. It checks the SHA-256 before promoting a new download. The launcher uses a 2,048-token context and lets llama.cpp fit GPU layers to the available memory. On a GeForce NOW session reporting 48 GiB of dedicated GPU memory, it offloaded all 61 layers of the Q8_0 model.

Run `limessh chat` on the Mac and keep that terminal open. It starts the server on Windows loopback port 18764, or attaches to an existing server for the same model. Once ready, it opens a Mac loopback URL forwarded over SSH. Ctrl+C closes that connection. Closing the connection that started the server also ends inference for other attached browsers. A new tunnel can have a different local URL.
