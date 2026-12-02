import { readFileSync, writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

const renderer = fileURLToPath(import.meta.resolve('docx-preview'))
let source = readFileSync(renderer, 'utf8')

function replace(original, corrected) {
  if (source.includes(corrected)) return
  if (!source.includes(original)) throw new Error('Проверь совместимость исправлений с версией docx-preview.')
  source = source.replace(original, () => corrected)
}

replace('case "tblInd":\n                    this.parseIndentation(c, style);',
  '    this.parseIndentation(c, style);\n                    break;\n                case "tblInd":\n                    style["margin-inline-start"] = values.valueOfMargin(c);')
replace('selector = `.${this.className} ${style.target}, ` + selector;',
  'selector = `.${this.className} ${style.target}${style.target === subStyle.target ? "" : " " + subStyle.target}, ` + selector;')
replace('const pOffset = pbb.left + marginLeft;', 'const pOffset = pbb.left - marginLeft;')
replace('const pWidthPt = pbb.width * pixelToPoint;', 'const pWidthPt = (pbb.width + parseFloat(pcs.marginLeft)) * pixelToPoint;')

writeFileSync(renderer, source)
