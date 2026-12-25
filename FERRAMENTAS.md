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

## Corte pelo rosto

Quando a foto tem rosto, a `avaliacao` do `fotos.json` traz `rostos` e `posicao_sugerida`, e as prévias já saem nesse corte. Copie o valor para `foto_posicao` (no feed quadrado, use `posicao_sugerida_quadrado`).

- Aviso de "rosto cortado" ou "marca em cima do rosto" na posição sugerida: troque de foto antes do render.
- A ferramenta só acha rosto. Ela não sabe quem é a pessoa e pode errar com máscara, perfil ou foto de grupo: confira a prévia.

## Quem votou o quê

`radar/votos/indice.json` lista as votações nominais do plenário da Câmara e do Senado dos últimos 60 dias, da mais nova para a mais antiga. O arquivo de cada uma traz o total, a contagem por partido e o voto de cada parlamentar. Atualiza uma vez por dia, às 22h.

Serve como fonte oficial de número e de voto. Antes de usar:

- Leia `o_que_se_votou`: "Sim" pode ser contra o trabalhador, conforme o texto votado. O sentido do voto você confirma na notícia, nunca só pelo arquivo.
- `total_confere: false` quer dizer que a contagem não bate com a da Câmara: não use o número.
- Quem está em "outros" não votou contra. Não escreva que faltou ou fugiu sem fonte.
- Use o partido do arquivo, que é o do dia do voto.
- Lista com nome de quem votou contra uma pauta é post sensível: passe pelo `revisor-sensivel-cbr`.

## Números de bolso

`radar/dados.json` traz direto da fonte o salário mínimo necessário (DIEESE), o desemprego (IBGE), a Selic e a inflação (Banco Central), com o número anterior, e a agenda do IBGE dos próximos 15 dias. Quando sai número novo, o `rodada_curta.py` mostra "número novo".

- É pauta nossa: arte com o número e o que ele muda no bolso, sem copiar gráfico de ninguém.
- Abra a página do órgão ou uma notícia que cite o número antes de publicar, e use como `fonte_primaria`. Se os dois não baterem, não publique.
- DIEESE não é órgão oficial: atribua ("segundo o DIEESE") e busque mais uma versão.
