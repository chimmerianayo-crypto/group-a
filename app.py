from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import or_
from werkzeug.middleware.proxy_fix import ProxyFix
import os

# Configuration
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.path.join(BASE_DIR, 'faq.db')

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app)
app.config['SECRET_KEY'] = 'change-this-secret'  # replace in production
app.config['SQLALCHEMY_DATABASE_URI'] = f'sqlite:///{DB_PATH}'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)


class FAQ(db.Model):
    __tablename__ = 'faqs'
    id = db.Column(db.Integer, primary_key=True)
    question = db.Column(db.String(255), nullable=False)
    answer = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(100), nullable=True)
    keywords = db.Column(db.String(255), nullable=True)  # comma-separated keywords

    def to_dict(self):
        return {
            'id': self.id,
            'question': self.question,
            'answer': self.answer,
            'category': self.category or '',
            'keywords': self.keywords or ''
        }


@app.cli.command('init-db')
def init_db_command():
    """Initialize the database and seed with some sample FAQs."""
    db.create_all()
    if FAQ.query.count() == 0:
        seed_faqs = [
            FAQ(
                question="How do I reset my online banking password?",
                answer=(
                    "To reset your password, click 'Forgot Password' on the login page, "
                    "enter your registered email or phone number, and follow the verification steps."
                ),
                category="Online Banking",
                keywords="password,reset,login,online banking"
            ),
            FAQ(
                question="What are your customer service hours?",
                answer="Our customer support is available 24/7 via phone and chat.",
                category="Support",
                keywords="support,hours,customer service,contact"
            ),
            FAQ(
                question="How can I open a new savings account?",
                answer=(
                    "You can apply online through our Accounts page or visit any branch with a valid ID and proof of address."
                ),
                category="Accounts",
                keywords="open,new account,savings,apply"
            ),
            FAQ(
                question="What is the daily ATM withdrawal limit?",
                answer="The standard daily withdrawal limit is $500. Limits may vary by account type.",
                category="Cards",
                keywords="atm,withdrawal limit,cash,card"
            ),
        ]
        db.session.add_all(seed_faqs)
        db.session.commit()
        print('Database initialized and seeded with sample FAQs.')
    else:
        print('Database already contains data. Skipping seeding.')


# Public routes
@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api/chat', methods=['POST'])
def api_chat():
    """
    A simple FAQ-matching chatbot endpoint.
    It matches the user's query to FAQs using case-insensitive substring and keyword search.
    Returns top matches sorted by a basic score.
    """
    data = request.get_json(force=True, silent=True) or {}
    query = (data.get('message') or '').strip()
    if not query:
        return jsonify({
            'message': 'Please provide a message.',
            'answers': []
        }), 400

    # naive scoring: count of keyword hits + substring presence
    q = query.lower()

    candidates = FAQ.query.filter(
        or_(FAQ.question.ilike(f'%{q}%'), FAQ.answer.ilike(f'%{q}%'), FAQ.keywords.ilike(f'%{q}%'))
    ).all()

    def score(faq: FAQ):
        s = 0
        if faq.question and q in faq.question.lower():
            s += 2
        if faq.answer and q in faq.answer.lower():
            s += 1
        if faq.keywords:
            for kw in [k.strip().lower() for k in faq.keywords.split(',') if k.strip()]:
                if kw and kw in q:
                    s += 1
        if faq.category and faq.category.lower() in q:
            s += 1
        return s

    ranked = sorted(candidates, key=score, reverse=True)[:5]

    if not ranked:
        # Fallback: return a generic suggestion and a few popular FAQs
        popular = FAQ.query.limit(3).all()
        return jsonify({
            'message': "I couldn't find an exact match. Here are some common questions:",
            'answers': [f.to_dict() for f in popular]
        })

    return jsonify({
        'message': 'Here are the answers I found:',
        'answers': [f.to_dict() for f in ranked]
    })


@app.route('/api/faqs', methods=['GET'])
def api_faqs():
    faqs = FAQ.query.order_by(FAQ.question.asc()).all()
    return jsonify([f.to_dict() for f in faqs])


# Admin routes (no authentication added for demo simplicity)
@app.route('/admin/faqs')
def admin_faqs():
    faqs = FAQ.query.order_by(FAQ.id.desc()).all()
    return render_template('admin_list.html', faqs=faqs)


@app.route('/admin/faqs/new', methods=['GET', 'POST'])
def admin_new_faq():
    if request.method == 'POST':
        question = (request.form.get('question') or '').strip()
        answer = (request.form.get('answer') or '').strip()
        category = (request.form.get('category') or '').strip() or None
        keywords = (request.form.get('keywords') or '').strip() or None
        if not question or not answer:
            flash('Question and Answer are required.', 'error')
            return render_template('admin_form.html', faq=None)
        faq = FAQ(question=question, answer=answer, category=category, keywords=keywords)
        db.session.add(faq)
        db.session.commit()
        flash('FAQ created successfully.', 'success')
        return redirect(url_for('admin_faqs'))
    return render_template('admin_form.html', faq=None)


@app.route('/admin/faqs/<int:faq_id>/edit', methods=['GET', 'POST'])
def admin_edit_faq(faq_id):
    faq = FAQ.query.get_or_404(faq_id)
    if request.method == 'POST':
        question = (request.form.get('question') or '').strip()
        answer = (request.form.get('answer') or '').strip()
        category = (request.form.get('category') or '').strip() or None
        keywords = (request.form.get('keywords') or '').strip() or None
        if not question or not answer:
            flash('Question and Answer are required.', 'error')
            return render_template('admin_form.html', faq=faq)
        faq.question = question
        faq.answer = answer
        faq.category = category
        faq.keywords = keywords
        db.session.commit()
        flash('FAQ updated successfully.', 'success')
        return redirect(url_for('admin_faqs'))
    return render_template('admin_form.html', faq=faq)


@app.route('/admin/faqs/<int:faq_id>/delete', methods=['POST'])
def admin_delete_faq(faq_id):
    faq = FAQ.query.get_or_404(faq_id)
    db.session.delete(faq)
    db.session.commit()
    flash('FAQ deleted.', 'success')
    return redirect(url_for('admin_faqs'))


if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(host='0.0.0.0', port=5000, debug=True)
