const MAX_FILE_MB = 12
const MAX_FILE_BYTES = MAX_FILE_MB * 1024 * 1024
export const INVALID_UPLOAD = `Выберите один файл JPG, PNG, DOCX, PDF или TXT размером до ${MAX_FILE_MB} МБ.`
const FILE_TYPES = new Map([
  ['.jpg', 'image/jpeg'],
  ['.jpeg', 'image/jpeg'],
  ['.png', 'image/png'],
  ['.docx', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'],
  ['.pdf', 'application/pdf'],
  ['.txt', 'text/plain'],
])
export const ACCEPTED_FILES = [...FILE_TYPES.keys()].join(',')

function getDocumentType(file: File) {
  return (
    FILE_TYPES.get(file.name.slice(file.name.lastIndexOf('.')).toLowerCase()) ??
    (['image/jpeg', 'image/png'].includes(file.type) ? file.type : undefined)
  )
}

export function readDocumentUpload(files: FileList) {
  const file = files[0]
  if (!file) return
  const type = getDocumentType(file)
  if (files.length !== 1 || !type || !file.size || file.size > MAX_FILE_BYTES) return
  return new File([file], file.name, { type })
}
