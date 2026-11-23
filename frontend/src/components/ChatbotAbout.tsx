import ManagementDialog from './procedures/ManagementDialog';

export default function ChatbotAbout({ onClose }: { onClose: () => void }) {
  return <ManagementDialog title="Thông tin chatbot" wide drumHeader onClose={onClose}>
    <article className="chatbot-about">
      <header className="about-introduction"><img src="/trong-dong.png" alt="" /><div><h2>Tra cứu thông tin dịch vụ công</h2><p>Hiểu thủ tục. Chuẩn bị đầy đủ. Chủ động thực hiện.</p></div></header>
      <p>Chatbot là người bạn đồng hành giúp bạn tìm hiểu thủ tục hành chính bằng những câu hỏi gần gũi, dễ hiểu. Thay vì phải đọc và tìm từng mục trong nhiều tài liệu, bạn có thể đặt câu hỏi để tra cứu nội dung phù hợp và mở nguồn để đối chiếu.</p>
      <div className="about-feature-grid">
        <section><span className="about-number">01</span><h3>Tìm hiểu thủ tục</h3><p>Tra cứu nội dung thủ tục, điều kiện thực hiện và những thông tin cần biết trước khi chuẩn bị hồ sơ.</p></section>
        <section><span className="about-number">02</span><h3>Chuẩn bị hồ sơ</h3><p>Tìm thành phần hồ sơ, các bước thực hiện, cơ quan tiếp nhận, thời hạn và lệ phí khi tài liệu có thông tin.</p></section>
        <section><span className="about-number">03</span><h3>Xem thông tin tổng hợp</h3><p>Xem nhanh giải thích, điều kiện, bảng các bước và lệ phí của một thủ tục trong cùng một nơi.</p></section>
        <section><span className="about-number">04</span><h3>Đối chiếu nguồn</h3><p>Mở tài liệu đi kèm câu trả lời để kiểm tra nội dung, phạm vi áp dụng và thời điểm có hiệu lực.</p></section>
      </div>
      <section className="about-section"><h3>Dành cho ai?</h3><p><strong>Người dân:</strong> hỏi đáp, xem lại lịch sử trao đổi và chủ động chuẩn bị trước khi thực hiện thủ tục.</p><p><strong>Nhân sự hành chính công:</strong> quản lý thủ tục và tài liệu, kiểm tra, chỉnh sửa và duyệt nội dung trước khi công bố để tra cứu.</p></section>
      <section className="about-section"><h3>Bắt đầu như thế nào?</h3><ol><li>Đăng nhập hoặc đăng ký tài khoản người dân.</li><li>Nêu tên thủ tục và điều bạn muốn tìm hiểu, chẳng hạn “Đăng ký khai sinh cần giấy tờ gì?”.</li><li>Đọc câu trả lời, xem bản tổng hợp khi cần và mở tài liệu nguồn để đối chiếu.</li></ol><p>Bạn có thể tìm lại cuộc trò chuyện cũ, ghim hội thoại cần theo dõi hoặc xóa những nội dung không còn cần thiết.</p></section>
      <section className="about-section"><h3>Ai xây dựng chatbot?</h3><p>Chatbot được xây dựng bởi người thực hiện dự án “Tra cứu thông tin dịch vụ công”, với mong muốn giúp việc tìm hiểu thủ tục trở nên thuận tiện và dễ tiếp cận hơn. Nội dung thủ tục trong kho được nhân sự quản lý kiểm tra và duyệt trước khi công bố.</p></section>
      <section className="about-note"><h3>Tra cứu để chuẩn bị tốt hơn</h3><p>Câu trả lời phụ thuộc vào tài liệu đã được cung cấp. Khi thiếu thông tin, chatbot sẽ thông báo để bạn bổ sung hoặc đối chiếu thêm. Với trường hợp cụ thể, hãy xác nhận cùng cơ quan tiếp nhận trước khi nộp hồ sơ; chatbot hỗ trợ tra cứu, không tiếp nhận hồ sơ hay quyết định kết quả giải quyết.</p></section>
    </article>
  </ManagementDialog>;
}
