K=/e/dev/kestrel/knowledge/sources
for r in PowerShell-Docs windows-powershell-docs windowsserverdocs SupportArticles-docs windows-driver-docs win32 sysinternals; do
  if [ ! -d "$K/$r" ]; then
    git clone -q --depth 1 --filter=blob:none --sparse https://github.com/MicrosoftDocs/$r.git "$K/$r" && \
    git -C "$K/$r" sparse-checkout set --no-cone '*.md' '!**/media/**' '!**/images/**' && echo "$r ok $(find $K/$r -name '*.md' | wc -l) md" || echo "$r FAILED"
  fi
done
du -sh $K/*; echo DOCSDONE
