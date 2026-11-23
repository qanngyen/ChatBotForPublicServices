from sqlalchemy import select

from extensions import db
from models.conversation import Conversation, Message
from models.user import User
from tests.test_auth import citizen


def test_search_titles_contents_privacy_and_literal_wildcards(app):
    client = citizen(app, 'search-user')
    other = citizen(app, 'search-other')
    with app.app_context():
        owner = db.session.scalar(select(User).where(User.username == 'search-user'))
        stranger = db.session.scalar(select(User).where(User.username == 'search-other'))
        title = Conversation(user_id=owner.id, title='Alpha title')
        content = Conversation(user_id=owner.id, title='Old conversation')
        private = Conversation(user_id=stranger.id, title='Alpha private')
        literal = Conversation(user_id=owner.id, title='100%_done')
        db.session.add_all([title, content, private, literal])
        db.session.flush()
        db.session.add(Message(conversation_id=content.id, role='user', content='ALPHA content', status='completed'))
        db.session.commit()
    response = client.get('/api/conversations', query_string={'q': 'alpha'})
    assert response.status_code == 200
    assert {item['title'] for item in response.json['conversations']} == {'Alpha title', 'ALPHA content'}
    assert len(client.get('/api/conversations', query_string={'q': 'alpha', 'limit': 1, 'offset': 1}).json['conversations']) == 1
    assert [item['title'] for item in client.get('/api/conversations', query_string={'q': '%_'}).json['conversations']] == ['100%_done']
    assert len(other.get('/api/conversations', query_string={'q': 'alpha'}).json['conversations']) == 1
    assert client.get('/api/conversations', query_string={'q': 'x' * 201}).status_code == 400


def test_history_title_is_the_full_first_question_and_stays_unchanged(app):
    client = citizen(app, 'title-user')
    first_question = 'Câu hỏi đầu tiên ' + 'nội dung dài ' * 30
    with app.app_context():
        owner = db.session.scalar(select(User).where(User.username == 'title-user'))
        conversation = Conversation(user_id=owner.id, title='Tên bị cắt cũ')
        db.session.add(conversation)
        db.session.flush()
        conversation_id = conversation.id
        db.session.add_all([
            Message(conversation_id=conversation_id, role='user', content=first_question),
            Message(conversation_id=conversation_id, role='assistant', content='Trả lời'),
            Message(conversation_id=conversation_id, role='user', content='Câu hỏi thứ hai'),
        ])
        db.session.commit()
    expected = ' '.join(first_question.split())
    assert client.get('/api/conversations').json['conversations'][0]['title'] == expected
    assert client.get(f'/api/conversations/{conversation_id}').json['conversation']['title'] == expected
