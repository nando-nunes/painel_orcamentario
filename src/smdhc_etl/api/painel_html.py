"""HTML autocontido do Painel Gráfico de Cargas e Auditoria ETL (servido em ``GET /painel``)."""

from typing import Final

__all__ = ["HTML_PAINEL"]

HTML_PAINEL: Final[str] = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Painel de Cargas ETL - DW SMDHC</title>
  <style>
    :root {
      --bg: #0f172a;
      --bg-card: #1e293b;
      --bg-hover: #334155;
      --border: #334155;
      --text: #f8fafc;
      --muted: #94a3b8;
      --accent: #38bdf8;
      --accent-dark: #0284c7;
      --ok: #22c55e;
      --ok-bg: rgba(34, 197, 94, 0.14);
      --warn: #f59e0b;
      --warn-bg: rgba(245, 158, 11, 0.14);
      --err: #ef4444;
      --err-bg: rgba(239, 68, 68, 0.14);
      --info: #a855f7;
      --info-bg: rgba(168, 85, 247, 0.14);
      --neutral: #64748b;
      --neutral-bg: rgba(100, 116, 139, 0.18);
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.45;
    }
    header {
      background: #0b1120;
      border-bottom: 1px solid var(--border);
      padding: 16px 24px;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
    }
    .brand h1 {
      margin: 0;
      font-size: 1.25rem;
      font-weight: 700;
      letter-spacing: -0.01em;
    }
    .brand p {
      margin: 2px 0 0;
      font-size: 0.82rem;
      color: var(--muted);
    }
    .header-actions {
      display: flex;
      align-items: center;
      gap: 10px;
      flex-wrap: wrap;
    }
    .container {
      max-width: 1480px;
      margin: 0 auto;
      padding: 20px 24px 48px;
    }
    .kpis {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
      gap: 14px;
      margin-bottom: 20px;
    }
    .kpi-card {
      background: var(--bg-card);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 14px 16px;
    }
    .kpi-label {
      font-size: 0.76rem;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: var(--muted);
      margin-bottom: 6px;
    }
    .kpi-value {
      font-size: 1.65rem;
      font-weight: 700;
      font-variant-numeric: tabular-nums;
    }
    .kpi-sub {
      margin-top: 6px;
      font-size: 0.78rem;
      color: var(--muted);
      display: flex;
      gap: 8px;
      flex-wrap: wrap;
    }
    .tabs {
      display: flex;
      gap: 6px;
      border-bottom: 1px solid var(--border);
      margin-bottom: 18px;
      flex-wrap: wrap;
    }
    .tab-btn {
      background: transparent;
      color: var(--muted);
      border: none;
      border-bottom: 2px solid transparent;
      padding: 10px 16px;
      font-size: 0.9rem;
      font-weight: 600;
      cursor: pointer;
      transition: all 0.15s;
    }
    .tab-btn:hover { color: var(--text); }
    .tab-btn.active {
      color: var(--accent);
      border-bottom-color: var(--accent);
    }
    .tab-panel { display: none; }
    .tab-panel.active { display: block; }
    .toolbar {
      display: flex;
      gap: 10px;
      align-items: center;
      flex-wrap: wrap;
      margin-bottom: 14px;
      background: var(--bg-card);
      border: 1px solid var(--border);
      padding: 12px 14px;
      border-radius: 8px;
    }
    input, select, button {
      font-family: inherit;
      font-size: 0.85rem;
      border-radius: 6px;
      border: 1px solid var(--border);
      background: #0f172a;
      color: var(--text);
      padding: 7px 11px;
    }
    input:focus, select:focus {
      outline: 1px solid var(--accent);
      border-color: var(--accent);
    }
    button.btn {
      background: var(--accent-dark);
      border-color: var(--accent-dark);
      color: #fff;
      font-weight: 600;
      cursor: pointer;
    }
    button.btn:hover { background: #0369a1; }
    button.btn-sec {
      background: var(--bg-card);
      color: var(--text);
      cursor: pointer;
    }
    button.btn-sec:hover { background: var(--bg-hover); }
    .card {
      background: var(--bg-card);
      border: 1px solid var(--border);
      border-radius: 10px;
      overflow: hidden;
      margin-bottom: 18px;
    }
    .card-header {
      padding: 12px 16px;
      border-bottom: 1px solid var(--border);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      flex-wrap: wrap;
    }
    .card-header h2 {
      margin: 0;
      font-size: 0.98rem;
      font-weight: 600;
    }
    .table-wrap {
      overflow-x: auto;
      max-height: 620px;
      overflow-y: auto;
    }
    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 0.83rem;
      font-variant-numeric: tabular-nums;
    }
    th, td {
      padding: 9px 12px;
      text-align: left;
      border-bottom: 1px solid rgba(51, 65, 85, 0.65);
      white-space: nowrap;
    }
    th {
      position: sticky;
      top: 0;
      background: #131c31;
      color: var(--muted);
      font-weight: 600;
      text-transform: uppercase;
      font-size: 0.73rem;
      letter-spacing: 0.03em;
      z-index: 1;
    }
    tr:hover td { background: rgba(51, 65, 85, 0.35); }
    .num { text-align: right; }
    .badge {
      display: inline-block;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 0.72rem;
      font-weight: 700;
      letter-spacing: 0.03em;
    }
    .b-sucesso, .b-ok { color: var(--ok); background: var(--ok-bg); }
    .b-parcial { color: var(--warn); background: var(--warn-bg); }
    .b-erro, .b-erro_http, .b-erro_protocolo { color: var(--err); background: var(--err-bg); }
    .b-vazio, .b-sem_registros { color: var(--muted); background: var(--neutral-bg); }
    .b-em_andamento { color: var(--info); background: var(--info-bg); }
    .alert {
      padding: 12px 16px;
      border-radius: 8px;
      margin-bottom: 16px;
      border: 1px solid var(--border);
      background: rgba(245, 158, 11, 0.1);
      color: #fde68a;
      font-size: 0.85rem;
      display: none;
    }
    .grid-2 {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 18px;
    }
    @media (max-width: 1100px) {
      .grid-2 { grid-template-columns: 1fr; }
    }
    pre.json-box {
      margin: 0;
      padding: 10px;
      background: #0b1120;
      border: 1px solid var(--border);
      border-radius: 6px;
      font-size: 0.76rem;
      color: #cbd5e1;
      overflow-x: auto;
      max-width: 560px;
      white-space: pre-wrap;
      word-break: break-all;
    }
    .empty {
      padding: 28px;
      text-align: center;
      color: var(--muted);
      font-size: 0.88rem;
    }
    .mono { font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; }
    .meta-grid {
      padding: 14px 16px;
      font-size: 0.84rem;
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
      gap: 12px;
    }
  </style>
</head>
<body>
  <header>
    <div class="brand">
      <h1>Painel de Cargas e Auditoria ETL - DW SMDHC v5.1.0</h1>
      <p>
        Monitoramento visual de controle_carga, etl_requisicao, erro_registro_carga,
        dw_smdhc e api_smdhc
      </p>
    </div>
    <div class="header-actions">
      <span id="badge-banco" class="badge b-vazio">Verificando banco...</span>
      <span id="lbl-atualizado" style="font-size:0.8rem;color:var(--muted)"></span>
      <button class="btn" onclick="carregarTudo()">Atualizar Dados</button>
    </div>
  </header>

  <div class="container">
    <div id="alerta-geral" class="alert"></div>

    <div class="kpis">
      <div class="kpi-card">
        <div class="kpi-label">Total de Cargas (Histórico)</div>
        <div class="kpi-value" id="kpi-cargas">-</div>
        <div class="kpi-sub" id="kpi-cargas-sub"></div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Cobertura Fase 1 (Endpoints)</div>
        <div class="kpi-value" id="kpi-cobertura">-</div>
        <div class="kpi-sub">Endpoints com ao menos 1 carga</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Requisições Executadas</div>
        <div class="kpi-value" id="kpi-req">-</div>
        <div class="kpi-sub">Páginas API-SOF + arquivos Painel</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Linhas Lidas na Origem</div>
        <div class="kpi-value" id="kpi-lidas">-</div>
        <div class="kpi-sub">Registros brutos processados</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Linhas Gravadas no DW</div>
        <div class="kpi-value" id="kpi-gravadas">-</div>
        <div class="kpi-sub" id="kpi-gravadas-sub"></div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Registros Rejeitados</div>
        <div class="kpi-value" id="kpi-rejeitadas">-</div>
        <div class="kpi-sub">Isolados em erro_registro_carga</div>
      </div>
    </div>

    <div class="tabs">
      <button class="tab-btn active" onclick="ativarAba('cargas', this)">
        1. Histórico de Cargas
      </button>
      <button class="tab-btn" onclick="ativarAba('detalhe', this)">
        2. Requisições e Erros da Carga
      </button>
      <button class="tab-btn" onclick="ativarAba('inventario', this)">
        3. Cobertura dos 28 Endpoints &amp; Tabelas DW
      </button>
      <button class="tab-btn" onclick="ativarAba('views', this)">
        4. Explorador das 22 Views (api_smdhc)
      </button>
    </div>

    <div id="aba-cargas" class="tab-panel active">
      <div class="toolbar">
        <label>Status:
          <select id="filtro-status" onchange="renderizarCargas()">
            <option value="">Todos</option>
            <option value="SUCESSO">SUCESSO</option>
            <option value="PARCIAL">PARCIAL</option>
            <option value="VAZIO">VAZIO</option>
            <option value="ERRO">ERRO</option>
            <option value="EM_ANDAMENTO">EM_ANDAMENTO</option>
          </select>
        </label>
        <label>Origem:
          <select id="filtro-origem" onchange="renderizarCargas()">
            <option value="">Todas</option>
            <option value="SOF_API">SOF_API</option>
            <option value="PAINEL">PAINEL</option>
            <option value="CADASTRO">CADASTRO</option>
          </select>
        </label>
        <input
          type="text"
          id="filtro-busca"
          placeholder="Filtrar por endpoint, código ou ID..."
          oninput="renderizarCargas()"
          style="min-width:260px"
        />
        <label>Limite:
          <select id="filtro-ultimas" onchange="carregarResumo()">
            <option value="100">Últimas 100</option>
            <option value="250" selected>Últimas 250</option>
            <option value="500">Últimas 500</option>
          </select>
        </label>
      </div>

      <div class="card">
        <div class="card-header">
          <h2>Execuções Registradas (dw_smdhc.controle_carga + vw_qualidade_carga)</h2>
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <span id="contador-cargas" style="font-size:0.82rem;color:var(--muted)"></span>
            <button class="btn-sec" onclick="exportarDados('cargas', 'json')">
              ⬇ Exportar JSON
            </button>
            <button class="btn-sec" onclick="exportarDados('cargas', 'csv')">
              ⬇ Exportar CSV
            </button>
          </div>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>ID</th>
                <th>Status</th>
                <th>Origem</th>
                <th>Endpoint</th>
                <th>Competência</th>
                <th>Tipo</th>
                <th>Iniciado em</th>
                <th>Duração</th>
                <th class="num">Req. (OK/Erro)</th>
                <th class="num">Lidas</th>
                <th class="num">Inseridas</th>
                <th class="num">Atualiz.</th>
                <th class="num">Rejeit.</th>
                <th>Ação</th>
              </tr>
            </thead>
            <tbody id="tbody-cargas">
              <tr><td colspan="14" class="empty">Carregando histórico de cargas...</td></tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <div id="aba-detalhe" class="tab-panel">
      <div class="toolbar">
        <label>Selecionar Carga (id_carga):
          <select
            id="select-id-carga"
            onchange="carregarDetalheCarga(this.value)"
            style="min-width:360px"
          >
            <option value="">Selecione uma carga...</option>
          </select>
        </label>
        <button class="btn-sec" onclick="recarregarDetalheAtual()">Recarregar Detalhe</button>
      </div>

      <div id="resumo-carga-selecionada" class="card" style="display:none">
        <div class="card-header">
          <h2 id="titulo-carga-detalhe">Detalhes da Carga</h2>
          <span id="badge-carga-detalhe"></span>
        </div>
        <div class="meta-grid" id="meta-carga-detalhe"></div>
      </div>

      <div class="card">
        <div class="card-header">
          <h2>Requisições da Carga (dw_smdhc.etl_requisicao)</h2>
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <span id="contador-req-detalhe" style="font-size:0.82rem;color:var(--muted)"></span>
            <button class="btn-sec" onclick="exportarDados('requisicoes', 'json')">
              ⬇ Exportar JSON
            </button>
            <button class="btn-sec" onclick="exportarDados('requisicoes', 'csv')">
              ⬇ Exportar CSV
            </button>
          </div>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>ID Req</th>
                <th>Endpoint</th>
                <th>Método</th>
                <th>Pág / Total</th>
                <th>Ano / Mês</th>
                <th>HTTP</th>
                <th>Status SOF</th>
                <th class="num">Registros</th>
                <th>Parâmetros</th>
                <th>URL / Mensagem</th>
              </tr>
            </thead>
            <tbody id="tbody-requisicoes">
              <tr>
                <td colspan="10" class="empty">
                  Selecione uma carga para inspecionar suas requisições.
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h2>Registros Rejeitados na Carga (dw_smdhc.erro_registro_carga)</h2>
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <span id="contador-err-detalhe" style="font-size:0.82rem;color:var(--muted)"></span>
            <button class="btn-sec" onclick="exportarDados('erros', 'json')">
              ⬇ Exportar JSON
            </button>
            <button class="btn-sec" onclick="exportarDados('erros', 'csv')">
              ⬇ Exportar CSV
            </button>
          </div>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>ID Erro</th>
                <th>ID Req</th>
                <th>Tabela Destino</th>
                <th>Categoria</th>
                <th>Chave Registro</th>
                <th>Motivo do Erro</th>
                <th>Dados Rejeitados (JSON)</th>
              </tr>
            </thead>
            <tbody id="tbody-rejeitados">
              <tr>
                <td colspan="7" class="empty">
                  Selecione uma carga para inspecionar eventuais registros rejeitados.
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <div id="aba-inventario" class="tab-panel">
      <div class="grid-2">
        <div class="card">
          <div class="card-header">
            <h2>Cobertura dos 28 Endpoints em Escopo (Fase 1)</h2>
            <span id="contador-endpoints" style="font-size:0.82rem;color:var(--muted)"></span>
          </div>
          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Endpoint</th>
                  <th>Origem</th>
                  <th>Último Status</th>
                  <th>Competência</th>
                  <th class="num">Cargas</th>
                  <th class="num">Lidas</th>
                  <th class="num">Inseridas</th>
                  <th class="num">Atualiz.</th>
                  <th class="num">Rejeit.</th>
                </tr>
              </thead>
              <tbody id="tbody-cobertura">
                <tr><td colspan="9" class="empty">Carregando cobertura...</td></tr>
              </tbody>
            </table>
          </div>
        </div>

        <div class="card">
          <div class="card-header">
            <h2>Contagem de Registros nas Tabelas de dw_smdhc</h2>
            <select id="filtro-tipo-tabela" onchange="renderizarTabelasDw()">
              <option value="">Todas (48 tabelas)</option>
              <option value="FATO">Tabelas Fato (f_*)</option>
              <option value="DIMENSAO">Dimensões (d_* sem membro -1)</option>
              <option value="PONTE">Pontes (b_*)</option>
            </select>
          </div>
          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Tabela (dw_smdhc)</th>
                  <th>Camada</th>
                  <th class="num">Registros Gravados</th>
                </tr>
              </thead>
              <tbody id="tbody-tabelas-dw">
                <tr><td colspan="3" class="empty">Carregando contagens do DW...</td></tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>

    <div id="aba-views" class="tab-panel">
      <div class="toolbar">
        <label>View (api_smdhc):
          <select id="select-view" onchange="aoTrocarView()" style="min-width:280px"></select>
        </label>
        <label>Filtrar coluna:
          <select id="select-filtro-coluna"></select>
        </label>
        <input type="text" id="input-filtro-valor" placeholder="Valor exato (ex.: 2026)" />
        <label>Limite:
          <select id="select-view-limite" onchange="resetarPaginaView()">
            <option value="25">25 linhas</option>
            <option value="50" selected>50 linhas</option>
            <option value="100">100 linhas</option>
          </select>
        </label>
        <button class="btn" onclick="resetarPaginaView()">Consultar View</button>
        <button class="btn-sec" onclick="limparFiltroView()">Limpar Filtro</button>
      </div>

      <div class="card">
        <div class="card-header">
          <h2 id="titulo-view-atual">Explorador de Views Públicas (api_smdhc)</h2>
          <div style="display:flex;align-items:center;gap:10px">
            <span id="info-paginacao-view" style="font-size:0.82rem;color:var(--muted)"></span>
            <button class="btn-sec" onclick="mudarPaginaView(-1)">◀ Anterior</button>
            <button class="btn-sec" onclick="mudarPaginaView(1)">Próxima ▶</button>
          </div>
        </div>
        <div class="table-wrap">
          <table id="tabela-view-dados">
            <thead id="thead-view"></thead>
            <tbody id="tbody-view">
              <tr><td class="empty">Selecione uma view e clique em Consultar View.</td></tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </div>

  <script>
    let ESTADO = {
      cargas: [],
      cobertura: [],
      tabelasDw: [],
      viewsCatalogo: [],
      viewOffset: 0,
      idCargaAtual: null,
    };

    const fmtInt = (v) => (v === null || v === undefined ? "-" : Number(v).toLocaleString("pt-BR"));
    const esc = (s) => {
      if (s === null || s === undefined) return "";
      return String(s)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
    };

    function fmtDataHora(iso) {
      if (!iso) return "-";
      const d = new Date(iso);
      if (isNaN(d.getTime())) return esc(iso);
      return d.toLocaleString("pt-BR");
    }

    function badgeStatus(st) {
      if (!st) return '<span class="badge b-vazio">-</span>';
      const cls = "b-" + String(st).toLowerCase();
      return `<span class="badge ${esc(cls)}">${esc(st)}</span>`;
    }

    function ativarAba(nome, btn) {
      document.querySelectorAll(".tab-panel").forEach((el) => el.classList.remove("active"));
      document.querySelectorAll(".tab-btn").forEach((el) => el.classList.remove("active"));
      document.getElementById("aba-" + nome).classList.add("active");
      if (btn) btn.classList.add("active");
    }

    function exportarDados(tipo, formato) {
      const params = new URLSearchParams({ formato: String(formato), limite: "1000" });
      if ((tipo === "requisicoes" || tipo === "erros") && ESTADO.idCargaAtual) {
        params.set("id_carga", String(ESTADO.idCargaAtual));
      }
      const url = `/painel/api/exportar/${encodeURIComponent(tipo)}?${params.toString()}`;
      window.location.assign(url);
    }

    function exibirAlerta(msg) {
      const box = document.getElementById("alerta-geral");
      if (!msg) {
        box.style.display = "none";
        box.textContent = "";
      } else {
        box.style.display = "block";
        box.textContent = msg;
      }
    }

    async function verificarSaude() {
      const badge = document.getElementById("badge-banco");
      try {
        const r = await fetch("/saude/banco");
        if (r.ok) {
          badge.className = "badge b-sucesso";
          badge.textContent = "Banco Conectado";
        } else {
          badge.className = "badge b-parcial";
          badge.textContent = "Leitura pendente (.env)";
        }
      } catch (e) {
        badge.className = "badge b-erro";
        badge.textContent = "Erro de conexão";
      }
    }

    async function carregarResumo() {
      const ultimas = document.getElementById("filtro-ultimas").value || "250";
      try {
        const resp = await fetch(`/painel/api/resumo?ultimas=${encodeURIComponent(ultimas)}`);
        if (!resp.ok) {
          const prob = await resp.json().catch(() => ({}));
          const padrao = "Verifique se SMDHC_DB_ESCRITA_SENHA está definida no .env.";
          exibirAlerta(prob.detail || "Não foi possível consultar dw_smdhc. " + padrao);
          return;
        }
        exibirAlerta("");
        const dados = await resp.json();
        ESTADO.cargas = dados.cargas || [];
        ESTADO.cobertura = dados.cobertura_endpoints || [];
        ESTADO.tabelasDw = dados.tabelas_dw || [];
        renderizarKpis(dados.kpis || {});
        renderizarCargas();
        renderizarCobertura();
        renderizarTabelasDw();
        popularSelectCargas();
        document.getElementById("lbl-atualizado").textContent =
          "Atualizado às " + new Date().toLocaleTimeString("pt-BR");
      } catch (err) {
        exibirAlerta("Falha ao carregar resumo das cargas: " + String(err));
      }
    }

    function renderizarKpis(k) {
      document.getElementById("kpi-cargas").textContent = fmtInt(k.total_cargas || 0);
      const ps = k.por_status || {};
      document.getElementById("kpi-cargas-sub").innerHTML =
        `<span style="color:var(--ok)">✔ ${fmtInt(ps.SUCESSO || 0)}</span>` +
        `<span style="color:var(--warn)">⚠ ${fmtInt(ps.PARCIAL || 0)}</span>` +
        `<span style="color:var(--muted)">∅ ${fmtInt(ps.VAZIO || 0)}</span>` +
        `<span style="color:var(--err)">✖ ${fmtInt(ps.ERRO || 0)}</span>`;
      document.getElementById("kpi-cobertura").textContent =
        `${fmtInt(k.endpoints_executados || 0)} / ${fmtInt(k.endpoints_em_escopo || 28)}`;
      document.getElementById("kpi-req").textContent = fmtInt(k.total_requisicoes || 0);
      document.getElementById("kpi-lidas").textContent = fmtInt(k.total_linhas_lidas || 0);
      const ins = Number(k.total_linhas_inseridas || 0);
      const atu = Number(k.total_linhas_atualizadas || 0);
      document.getElementById("kpi-gravadas").textContent = fmtInt(ins + atu);
      document.getElementById("kpi-gravadas-sub").textContent =
        `${fmtInt(ins)} fatos inseridos • ${fmtInt(atu)} membros dim.`;
      const rej = k.total_linhas_rejeitadas || 0;
      document.getElementById("kpi-rejeitadas").textContent = fmtInt(rej);
    }

    function renderizarCargas() {
      const st = document.getElementById("filtro-status").value;
      const orig = document.getElementById("filtro-origem").value;
      const q = (document.getElementById("filtro-busca").value || "").toLowerCase().trim();

      const filtradas = ESTADO.cargas.filter((c) => {
        if (st && c.status !== st) return false;
        if (orig && c.cod_origem_dado !== orig) return false;
        if (q) {
          const partes = [
            c.id_carga,
            c.endpoint || "",
            c.codigo_execucao || "",
            c.competencia || "",
          ];
          if (!partes.join(" ").toLowerCase().includes(q)) return false;
        }
        return true;
      });

      document.getElementById("contador-cargas").textContent =
        `${filtradas.length} de ${ESTADO.cargas.length} cargas exibidas`;

      const tbody = document.getElementById("tbody-cargas");
      if (!filtradas.length) {
        const msg = "Nenhuma carga encontrada para os filtros selecionados.";
        tbody.innerHTML = `<tr><td colspan="14" class="empty">${msg}</td></tr>`;
        return;
      }

      tbody.innerHTML = filtradas
        .map((c) => {
          const temDur = c.duracao_segundos !== null && c.duracao_segundos !== undefined;
          const dur = temDur ? `${c.duracao_segundos}s` : "-";
          const temOk = c.qtd_requisicoes_ok !== null && c.qtd_requisicoes_ok !== undefined;
          const reqOk = temOk ? c.qtd_requisicoes_ok : c.qtd_requisicoes;
          const reqErr = c.qtd_requisicoes_erro || 0;
          const corErr = reqErr > 0 ? "var(--err)" : "var(--muted)";
          const corRej = c.qtd_linhas_rejeitadas > 0 ? "var(--warn)" : "inherit";
          const btnStyle = "padding:4px 9px;font-size:0.76rem";
          return `<tr>
            <td class="mono">#${esc(c.id_carga)}</td>
            <td>${badgeStatus(c.status)}</td>
            <td><span class="mono">${esc(c.cod_origem_dado)}</span></td>
            <td><strong>${esc(c.endpoint || "-")}</strong></td>
            <td class="mono">${esc(c.competencia || "-")}</td>
            <td>${esc(c.tipo_carga)}</td>
            <td>${fmtDataHora(c.iniciado_em)}</td>
            <td class="mono">${esc(dur)}</td>
            <td class="num">
              ${fmtInt(reqOk)} / <span style="color:${corErr}">${fmtInt(reqErr)}</span>
            </td>
            <td class="num">${fmtInt(c.qtd_linhas_lidas)}</td>
            <td class="num">${fmtInt(c.qtd_linhas_inseridas)}</td>
            <td class="num">${fmtInt(c.qtd_linhas_atualizadas)}</td>
            <td class="num" style="color:${corRej}">${fmtInt(c.qtd_linhas_rejeitadas)}</td>
            <td>
              <button
                class="btn-sec"
                style="${btnStyle}"
                onclick="inspecionarCarga(${Number(c.id_carga)})"
              >
                Detalhes
              </button>
            </td>
          </tr>`;
        })
        .join("");
    }

    function popularSelectCargas() {
      const sel = document.getElementById("select-id-carga");
      const atual = sel.value;
      sel.innerHTML =
        '<option value="">Selecione uma carga...</option>' +
        ESTADO.cargas
          .map((c) => {
            const id = esc(c.id_carga);
            const ep = esc(c.endpoint || c.codigo_execucao);
            const comp = esc(c.competencia || "s/ comp.");
            return `<option value="${id}">#${id} - [${esc(c.status)}] ${ep} (${comp})</option>`;
          })
          .join("");
      if (atual) sel.value = atual;
    }

    function inspecionarCarga(idCarga) {
      const botoes = document.querySelectorAll(".tab-btn");
      ativarAba("detalhe", botoes[1]);
      const sel = document.getElementById("select-id-carga");
      sel.value = String(idCarga);
      carregarDetalheCarga(idCarga);
    }

    function recarregarDetalheAtual() {
      const val = document.getElementById("select-id-carga").value;
      if (val) carregarDetalheCarga(val);
    }

    async function carregarDetalheCarga(idCarga) {
      if (!idCarga) return;
      ESTADO.idCargaAtual = idCarga;
      const resp = await fetch(`/painel/api/cargas/${encodeURIComponent(idCarga)}`);
      if (!resp.ok) return;
      const d = await resp.json();
      const c = d.carga;
      const cardResumo = document.getElementById("resumo-carga-selecionada");
      if (c) {
        cardResumo.style.display = "block";
        document.getElementById("titulo-carga-detalhe").textContent =
          `Carga #${c.id_carga} - ${c.endpoint || c.codigo_execucao}`;
        document.getElementById("badge-carga-detalhe").innerHTML = badgeStatus(c.status);
        const corMsg = c.mensagem_erro ? "var(--err)" : "var(--muted)";
        const txtMsg = esc(c.mensagem_erro || "Nenhum erro de carga");
        const contagens = [
          `Lidas: ${fmtInt(c.qtd_linhas_lidas)}`,
          `Inseridas: ${fmtInt(c.qtd_linhas_inseridas)}`,
          `Atualiz.: ${fmtInt(c.qtd_linhas_atualizadas)}`,
          `Rejeit.: ${fmtInt(c.qtd_linhas_rejeitadas)}`,
        ].join(" | ");
        document.getElementById("meta-carga-detalhe").innerHTML = `
          <div>
            <strong>Código de Execução:</strong><br>
            <span class="mono">${esc(c.codigo_execucao)}</span>
          </div>
          <div>
            <strong>Início / Fim:</strong><br>
            ${fmtDataHora(c.iniciado_em)} → ${fmtDataHora(c.finalizado_em)}
          </div>
          <div><strong>Contagens:</strong><br>${contagens}</div>
          <div>
            <strong>Mensagem de Erro:</strong><br>
            <span style="color:${corMsg}">${txtMsg}</span>
          </div>
        `;
      }

      const reqs = d.requisicoes || [];
      document.getElementById("contador-req-detalhe").textContent = `${reqs.length} requisições`;
      const tbodyReq = document.getElementById("tbody-requisicoes");
      if (!reqs.length) {
        const msg = "Nenhuma requisição registrada nesta carga.";
        tbodyReq.innerHTML = `<tr><td colspan="10" class="empty">${msg}</td></tr>`;
      } else {
        tbodyReq.innerHTML = reqs
          .map((r) => {
            const infoUrl = esc(r.mensagem_sof || r.url_sem_credencial || "-");
            const tdStyle = "max-width:340px;overflow:hidden;text-overflow:ellipsis";
            const anoMes = `${esc(r.ano_referencia ?? "-")} / ${esc(r.mes_referencia ?? "-")}`;
            return `<tr>
              <td class="mono">#${esc(r.id_requisicao)}</td>
              <td><strong>${esc(r.cod_endpoint)}</strong></td>
              <td class="mono">${esc(r.metodo)}</td>
              <td class="mono">${esc(r.num_pagina)} / ${esc(r.qtd_paginas ?? "-")}</td>
              <td class="mono">${anoMes}</td>
              <td class="mono">${esc(r.http_status ?? "-")}</td>
              <td>${badgeStatus(r.status_sof)}</td>
              <td class="num">${fmtInt(r.qtd_registros)}</td>
              <td><pre class="json-box">${esc(JSON.stringify(r.parametros || {}))}</pre></td>
              <td style="${tdStyle}" title="${infoUrl}">${infoUrl}</td>
            </tr>`;
          })
          .join("");
      }

      const rejs = d.rejeitados || [];
      document.getElementById("contador-err-detalhe").textContent = `${rejs.length} rejeições`;
      const tbodyErr = document.getElementById("tbody-rejeitados");
      if (!rejs.length) {
        const msg = "Nenhum registro rejeitado nesta carga.";
        tbodyErr.innerHTML = `<tr><td colspan="7" class="empty">${msg}</td></tr>`;
      } else {
        tbodyErr.innerHTML = rejs
          .map((e) => {
            const dadosJson = esc(JSON.stringify(e.dados_rejeitados || {}, null, 2));
            return `<tr>
              <td class="mono">#${esc(e.id_erro)}</td>
              <td class="mono">${esc(e.id_requisicao ?? "-")}</td>
              <td class="mono">${esc(e.tabela_destino)}</td>
              <td><span class="badge b-parcial">${esc(e.categoria_erro || "-")}</span></td>
              <td class="mono">${esc(e.chave_registro || "-")}</td>
              <td style="white-space:normal;max-width:320px">${esc(e.motivo_erro)}</td>
              <td><pre class="json-box">${dadosJson}</pre></td>
            </tr>`;
          })
          .join("");
      }
    }

    function renderizarCobertura() {
      const lista = ESTADO.cobertura;
      document.getElementById("contador-endpoints").textContent = `${lista.length} endpoints`;
      const tbody = document.getElementById("tbody-cobertura");
      if (!lista.length) {
        tbody.innerHTML = '<tr><td colspan="9" class="empty">Sem dados de cobertura.</td></tr>';
        return;
      }
      tbody.innerHTML = lista
        .map(
          (item) => `<tr>
            <td><strong>${esc(item.endpoint)}</strong></td>
            <td class="mono">${esc(item.origem)}</td>
            <td>${badgeStatus(item.ultimo_status)}</td>
            <td class="mono">${esc(item.ultima_competencia || "-")}</td>
            <td class="num">${fmtInt(item.qtd_execucoes)}</td>
            <td class="num">${fmtInt(item.total_lidas)}</td>
            <td class="num">${fmtInt(item.total_inseridas)}</td>
            <td class="num">${fmtInt(item.total_atualizadas)}</td>
            <td class="num">${fmtInt(item.total_rejeitadas)}</td>
          </tr>`
        )
        .join("");
    }

    function renderizarTabelasDw() {
      const filtro = document.getElementById("filtro-tipo-tabela").value;
      const lista = ESTADO.tabelasDw.filter((t) => !filtro || t.tipo === filtro);
      const tbody = document.getElementById("tbody-tabelas-dw");
      if (!lista.length) {
        tbody.innerHTML = '<tr><td colspan="3" class="empty">Sem contagens disponíveis.</td></tr>';
        return;
      }
      tbody.innerHTML = lista
        .map(
          (t) => `<tr>
            <td class="mono"><strong>${esc(t.tabela)}</strong></td>
            <td><span class="badge b-vazio">${esc(t.tipo)}</span></td>
            <td class="num"><strong>${fmtInt(t.total)}</strong></td>
          </tr>`
        )
        .join("");
    }

    async function carregarCatalogoViews() {
      try {
        const resp = await fetch("/v1/views");
        if (!resp.ok) return;
        ESTADO.viewsCatalogo = await resp.json();
        const sel = document.getElementById("select-view");
        sel.innerHTML = ESTADO.viewsCatalogo
          .map((v) => {
            const r = esc(v.recurso);
            return `<option value="${r}">${esc(v.nome)} (/v1/${r})</option>`;
          })
          .join("");
        aoTrocarView();
      } catch (e) {
        // Ignora se offline
      }
    }

    function aoTrocarView() {
      const recurso = document.getElementById("select-view").value;
      const view = ESTADO.viewsCatalogo.find((v) => v.recurso === recurso);
      const selCol = document.getElementById("select-filtro-coluna");
      if (!view) {
        selCol.innerHTML = '<option value="">Sem filtro</option>';
        return;
      }
      selCol.innerHTML =
        '<option value="">Sem filtro</option>' +
        (view.colunas_filtraveis || [])
          .map((c) => `<option value="${esc(c)}">${esc(c)}</option>`)
          .join("");
      ESTADO.viewOffset = 0;
      consultarViewAtual();
    }

    function resetarPaginaView() {
      ESTADO.viewOffset = 0;
      consultarViewAtual();
    }

    function limparFiltroView() {
      document.getElementById("select-filtro-coluna").value = "";
      document.getElementById("input-filtro-valor").value = "";
      resetarPaginaView();
    }

    function mudarPaginaView(direcao) {
      const limite = Number(document.getElementById("select-view-limite").value || 50);
      const novo = ESTADO.viewOffset + direcao * limite;
      if (novo < 0) return;
      ESTADO.viewOffset = novo;
      consultarViewAtual();
    }

    async function consultarViewAtual() {
      const recurso = document.getElementById("select-view").value;
      if (!recurso) return;
      const limite = Number(document.getElementById("select-view-limite").value || 50);
      const col = document.getElementById("select-filtro-coluna").value;
      const val = document.getElementById("input-filtro-valor").value.trim();

      const params = new URLSearchParams({
        limite: String(limite),
        deslocamento: String(ESTADO.viewOffset),
        incluir_total: "true",
      });
      if (col && val !== "") {
        params.set(col, val);
      }

      document.getElementById("titulo-view-atual").textContent = `api_smdhc.vw_${recurso}`;
      const thead = document.getElementById("thead-view");
      const tbody = document.getElementById("tbody-view");
      tbody.innerHTML = '<tr><td class="empty">Consultando view...</td></tr>';

      try {
        const resp = await fetch(`/v1/${encodeURIComponent(recurso)}?${params.toString()}`);
        const corpo = await resp.json();
        if (!resp.ok) {
          thead.innerHTML = "";
          const erroTxt = esc(corpo.detail || "Não foi possível ler a view.");
          tbody.innerHTML = `<tr><td class="empty" style="color:var(--warn)">${erroTxt}</td></tr>`;
          return;
        }
        const itens = corpo.itens || [];
        const total = corpo.total ?? itens.length;
        const ini = itens.length ? ESTADO.viewOffset + 1 : 0;
        const fim = ESTADO.viewOffset + itens.length;
        document.getElementById("info-paginacao-view").textContent =
          `Exibindo ${fmtInt(ini)}-${fmtInt(fim)} de ${fmtInt(total)} registros`;

        const viewMeta = ESTADO.viewsCatalogo.find((v) => v.recurso === recurso);
        const colunas = viewMeta ? viewMeta.colunas : Object.keys(itens[0] || {});
        thead.innerHTML = `<tr>${colunas.map((c) => `<th>${esc(c)}</th>`).join("")}</tr>`;
        if (!itens.length) {
          const span = colunas.length || 1;
          const msg = "Nenhum registro encontrado nesta view.";
          tbody.innerHTML = `<tr><td colspan="${span}" class="empty">${msg}</td></tr>`;
          return;
        }
        const nuloHtml = '<span style="color:var(--muted)">NULL</span>';
        tbody.innerHTML = itens
          .map(
            (linha) =>
              `<tr>${colunas
                .map((c) => {
                  const v = linha[c];
                  return `<td>${v === null || v === undefined ? nuloHtml : esc(v)}</td>`;
                })
                .join("")}</tr>`
          )
          .join("");
      } catch (err) {
        const msg = esc(err);
        tbody.innerHTML = `<tr><td class="empty" style="color:var(--err)">Erro: ${msg}</td></tr>`;
      }
    }

    async function carregarTudo() {
      await Promise.all([verificarSaude(), carregarResumo(), carregarCatalogoViews()]);
    }

    window.addEventListener("DOMContentLoaded", carregarTudo);
  </script>
</body>
</html>
"""
