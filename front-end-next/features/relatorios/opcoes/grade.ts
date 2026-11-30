/**
 * Grades comuns dos gráficos cartesianos (`BarChart` e `LineChart`) do módulo de relatórios.
 *
 * `containLabel: true` faz a área do gráfico recuar conforme a largura real do rótulo do eixo, para que
 * os rótulos dos eixos não sejam cortados na borda do contêiner (Requisito 8.18). Em ECharts 6 isso
 * depende de `LegacyGridContainLabel`, registrado em `EChart.tsx`.
 * A rosca e o treemap não têm eixos cartesianos e não usam estas grades.
 */
export const GRADE_CARTESIANA = { containLabel: true, left: 8, right: 16, top: 24, bottom: 8 } as const

/**
 * Barras verticais (e barras com linha) com legenda no topo: `top` maior mantém a legenda longe das
 * barras e dos rótulos mais altos do eixo de valor; `bottom` deixa folga para rótulos inclinados.
 */
export const GRADE_COM_LEGENDA = { containLabel: true, left: 8, right: 16, top: 56, bottom: 16 } as const

/** Barras verticais sem legenda: topo e base com folga para o rótulo mais alto e os rótulos inclinados. */
export const GRADE_BARRAS_VERTICAIS = { containLabel: true, left: 8, right: 16, top: 40, bottom: 16 } as const
