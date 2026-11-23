export default function DocumentMetadataFields() {
  return <details className="document-metadata">
    <summary>Thông tin tài liệu: hiệu lực, cơ quan, phiên bản (tùy chọn)</summary>
    <label>Cơ quan ban hành<input name="issuer" maxLength={300} /></label>
    <div className="form-row">
      <label>Hiệu lực từ<input name="effective_from" type="date" /></label>
      <label>Hiệu lực đến<input name="effective_until" type="date" /></label>
    </div>
    <label>Lĩnh vực<input name="category" maxLength={200} /></label>
    <label>Phiên bản<input name="version" maxLength={100} /></label>
    <label>Link công bố gốc<input name="source_url" type="url" maxLength={2000} /></label>
  </details>;
}
