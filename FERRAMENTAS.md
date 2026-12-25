# Ferramentas da rodada

Escolha do João em 25/12/2026. Leia nas rodadas completas, depois do MANUAL.md. Ferramenta que falhar não segura a rodada: siga como antes e anote no `--obs` do registro.

## Foto oficial

Primeira tentativa de foto quando a pauta tem político, Congresso, STF ou TSE. Grave `fila/<id>/sondar.json` e faça push:

`{"status": "sondar", "oficial": "Davi Alcolumbre", "urls": []}`

O robô procura no Flickr do Senado, do STF e do TSE e no Banco de Imagens da Câmara, e devolve no `fotos.json` as candidatas com `"origem": "oficial"`, já com `credito`, `licenca` e `legenda`.

- Use nome e sobrenome, ou uma ou duas palavras da cena ("plenário"). Todas as palavras precisam aparecer na legenda da foto.
- São fotos recentes. Se não vier nada, ponha em `urls` a busca do Wikimedia Commons ou siga a ordem do manual.
- Copie `credito` para `credito_foto` sem mudar. Foto do Senado leva a licença no crédito.
- Leia a `legenda`: confirme que é a pessoa e a ocasião certas.
- `aviso_credito` pede para conferir o nome do fotógrafo.
- Foto do Palácio do Planalto não serve para a arte: a licença não permite cortar nem pôr texto em cima.
