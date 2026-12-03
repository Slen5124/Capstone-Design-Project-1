# VPN owner and worker tools

`Client.ps1` generates the worker credential locally. `Owner.ps1` submits a public-key request over strict host-key-checked owner SSH to root-only `manage_vpn.py`. Owner connection paths and keys are supplied outside Git; never share owner configuration with workers.

These are separate from website client certificates and application HQ/field roles. Read the scripts before provisioning; installation, UAC, approval and revocation require the correct owner context. The loopback admin web is being extended with new hardware enrollment and is not included in this stable publication. No VPN is installed or enabled by Git/CI.
