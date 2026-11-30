# Front-end do Painel Orçamentário (Next.js 16)

Interface da Visão Executiva, do Processo SEI, de Fornecedores, Emendas, Contratos e das telas de ETL. O front não acessa o banco: chama a API Python pelo próprio servidor do Next, em `/api/smdhc/*` (rewrites de `next.config.ts`). O fluxo completo está em `docs/arquitetura.md`, seção 1.1.

## Pré-requisitos

- Linux (testado na EC2 com Ubuntu).
- Node.js 22 LTS. O Next 16.4.0 exige Node 20.9 ou mais recente.
- O ambiente Python da raiz do repositório (`.venv`), que sobe a API.
- Credenciais do banco ficam só no `.env` da raiz do repositório, lido pela API. O front não usa nenhuma credencial.

## Configuração

Copie o modelo e ajuste, se preciso:

```bash
cp .env.local.example .env.local
```

O front lê uma única variável:

| Variável | Padrão | Uso |
| --- | --- | --- |
| `SMDHC_API_URL` | `http://127.0.0.1:8000` | Endereço da API, usado pelos rewrites no servidor do Next |

Não existe `NEXT_PUBLIC_API_URL`. O navegador sempre usa o caminho relativo `/api/smdhc`. Os rewrites são gravados no build, então, depois de mudar `SMDHC_API_URL`, rode `npm run build` de novo.

Não grave segredos em `.env.local` nem em outro arquivo versionado. Os arquivos `.env*` estão no `.gitignore`.

## Passo a passo no Linux

1. Instale as dependências a partir do lockfile:

   ```bash
   cd front-end-next
   npm ci
   ```

2. Suba a API Python a partir da raiz do repositório, em `127.0.0.1:8000`:

   ```bash
   cd ..
   .venv/bin/smdhc-etl api servir
   ```

   As opções são `--host` e `--porta`, ou as variáveis `SMDHC_API_HOST` e `SMDHC_API_PORTA`. Para testar, `curl -s http://127.0.0.1:8000/saude` deve devolver `{"status":"ok","servico":"smdhc-etl","versao":"0.1.0"}`.

3. Gere o build de produção e suba o servidor do Next. Os dois comandos usam limite de heap, porque a EC2 tem 912 MB de RAM:

   ```bash
   cd front-end-next
   NODE_OPTIONS=--max-old-space-size=700 npm run build
   NODE_OPTIONS=--max-old-space-size=700 npm run start -- -p 3000
   ```

   O servidor escuta só em `127.0.0.1:3000`, porque o script `start` fixa `-H 127.0.0.1`. Abra `http://127.0.0.1:3000`.

## Memória na EC2 (912 MB)

- Rode o `npm run build` com a API parada, ou com outros processos pesados fechados. Medido nesta EC2, com a API no ar sobravam cerca de 120 MB, pouco para o build.
- Rode um comando Node de cada vez. Não rode `npm run build` e `npm run lint` ao mesmo tempo.
- Não use `npm run dev` nesta instância. O modo de desenvolvimento travou e corrompeu o diretório `.next`. Use o build e o `start`.

## Verificações

```bash
npx tsc --noEmit
npm run lint
npm run build
```

O lint deve terminar sem erros. Hoje restam 5 avisos, todos conhecidos e não corrigidos de propósito:

- `<img>` no cabeçalho (`components/Header.tsx`) e no perfil (`feature_login/features/Perfil.tsx`). Trocar por `next/image` mudaria a forma como a imagem é servida; a do perfil é uma URL externa e exigiria `remotePatterns`.
- `window.location.assign` no logout (`feature_login/components/OrgSwitcher.tsx`). A navegação completa é intencional: ela limpa o estado do cliente.
- Duas dependências de `useApi` (`hooks/useApi.ts`), por desenho do hook, que recebe as dependências como parâmetro.

## Estrutura

- `app/`: rotas do App Router. Cada `page.tsx` só renderiza a tela correspondente.
- `features/`: telas (Visão Executiva, Processo SEI, Fornecedores, Emendas, Contratos, ETL e Cadastros).
- `hooks/` e `lib/api.ts`: chamadas à API, sempre pelo caminho `/api/smdhc`.
- `lib/api-types.ts`: tipos gerados a partir do OpenAPI (ver abaixo).
- `feature_login/`: código de login e organização guardado para uso futuro. Não está ligado às rotas de `app/`.

## Tipos da API

`lib/api-types.ts` é gerado a partir de `schema.openapi.json` (OpenAPI 3.1 da FastAPI). Não edite o arquivo gerado à mão.

Para regenerar, escolha uma das duas fontes:

```bash
# 1. Sem subir a API: exporta o schema direto do código.
cd ../
.venv/bin/python -c "import json; from smdhc_etl.api.app import create_app; print(json.dumps(create_app().openapi(), ensure_ascii=False, indent=2, sort_keys=True))" > front-end-next/schema.openapi.json

# 2. Com a API no ar (.venv/bin/smdhc-etl api servir, em 127.0.0.1:8000):
curl -s http://127.0.0.1:8000/openapi.json -o schema.openapi.json
```

Depois rode `npm run gerar:tipos` dentro de `front-end-next/`.
