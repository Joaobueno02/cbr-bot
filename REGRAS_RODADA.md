# Regras da rodada que não estão no MANUAL.md

Estas regras do João viviam só no texto da tarefa agendada, onde os subagentes não enxergam. Aqui elas valem para quem apura, escreve e revisa. Onde conflitarem com o `MANUAL.md`, valem estas. Só o João muda este arquivo.

## Fonte única aceita (27/10/2026, acima da seção 3 do manual)

Não precisam de confirmação de outro veículo:
- **Órgão ou instituição oficial**, no próprio site, nota ou agência: TSE, TREs, STF, STJ e demais tribunais, Diário Oficial, Câmara, Senado, ministérios e governos, PF, MPs, TCU, CGU, Banco Central, IBGE, Ipea, Inep, Anvisa, Fiocruz, Butantan, Inpe, Embrapa, universidades e institutos federais e estaduais.
- **Post da @brasilforadacaverna (BFC).** Se a legenda dela citar a origem, abra a origem e use-a. O título nunca é mais conclusivo que o da BFC.

Grave a versão aberta em `apuracao` e o link em `fonte_primaria`. Atribua na legenda ("segundo o TSE", "segundo o Brasil Fora da Caverna"). Acusação de crime contra pessoa, rumor ou "teria" sem documento não sai só com a BFC: precisa de mais uma fonte.

## Acesso a sites (27/10/2026)

- Pode abrir qualquer portal de `bot/fontes.json` e os sites oficiais acima, sem pedir licença ao João.
- Radar e `cruzar.py` servem para achar a manchete, não o link. Nunca monte, adivinhe ou edite um endereço.
- **Só link devolvido pelo WebSearch abre sem pedir permissão.** Link tirado do radar, do `cruzar.py` ou de arquivo pede, ninguém responde e a leitura cai. Antes de abrir, busque a manchete com `allowed_domains` no veículo (um ou dois domínios por busca) e abra o link que a busca devolver.
- Testado em 25/12/2026: a busca devolve Agência Brasil, Metrópoles, CNN Brasil, CartaCapital e Gazeta do Povo. Não devolve g1 nem Folha, e recusa Poder360. Nesses três, vá direto a outro veículo com a mesma notícia.
- Bloqueou, pediu aprovação ou falhou: não insista, troque de veículo e anote o domínio. `news.google.com` não abre, e é o que mais aparece no radar: use a manchete dele para buscar o link direto.

## Descarte cedo (27/10/2026)

Decida se a pauta sai antes de escrever o `post.json` e antes de qualquer render. Cai já: apuração que não fecha 2 versões nem tem fonte única aceita; crime comum sem dimensão política ou social; assunto já publicado sem fato novo. O render serve para a arte, não para decidir se a notícia sai.

## Foto (27/10/2026)

Para medir candidatas, grave `fila/<id>/sondar.json` com `{"status": "sondar", "urls": [...]}` e faça push: o robô baixa, mede e devolve `fotos.json`. Escolha pela `avaliacao` do `fotos.json` antes do primeiro render: fora a candidata com aviso de ampliação, e confira as prévias `candidatas/NN-feed.jpg` e `NN-story.jpg`.

## Texto feito para ser enviado (29/10/2026)

- **Título:** 8 a 14 palavras, verbo ativo, abrindo pelo que pesa para quem trabalha. Número concreto vai no título, com o destaque `*...*` nele. Todo título tem um destaque.
- **Carrossel:** o slide 1 entrega o fato principal. Não escreva slide de fechamento; o render põe.
- **Crédito:** `credito_foto` no formato "Foto: Nome/Agência" e nomes curtos em `fontes`. O trecho do manual que fala em crédito acima do título ficou velho.
- **Legenda:** a última linha pede o envio, ligada ao assunto, sem repetir a frase de outro post. Em post de prazo ou direito pode pedir para salvar. Nunca "marque quem" nem "o que vocês acham?".

## Git (04/11/2026)

Não empurre correção de um `post.json` enquanto o robô estiver trabalhando nele. Espere o commit "bot: render/publicação" chegar.
