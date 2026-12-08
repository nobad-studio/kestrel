K=/e/dev/kestrel/knowledge/sources
sp() { git clone -q --depth 1 --filter=blob:none --sparse "$1" "$K/$2" && git -C "$K/$2" sparse-checkout set --no-cone "${@:3}" && echo "$2 ok $(find $K/$2 -type f \( -name '*.md' -o -name '*.yml' -o -name '*.json' \) | wc -l) files" || echo "$2 FAILED"; }
[ -d $K/windows-dev-docs ] || sp https://github.com/MicrosoftDocs/windows-dev-docs.git windows-dev-docs '*.md' '!**/media/**' '!**/images/**'
[ -d $K/WSL ] || sp https://github.com/MicrosoftDocs/WSL.git WSL '*.md'
[ -d $K/winget-cli ] || sp https://github.com/microsoft/winget-cli.git winget-cli '/doc/**' '*.md'
[ -d $K/mitre-attack ] || sp https://github.com/mitre/cti.git mitre-attack '/enterprise-attack/enterprise-attack.json' '/USAGE.md' '/LICENSE.txt'
[ -d $K/sigma ] || sp https://github.com/SigmaHQ/sigma.git sigma '/rules/windows/**' '/README.md' '/LICENSE'
du -sh $K/*; echo DOCS2DONE
