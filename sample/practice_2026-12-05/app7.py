import requests
from flask import Flask, session, render_template, redirect, url_for
from base64 import b64encode


app = Flask(__name__)
app.secret_key = 'You will never guess'

@app.route('/')
def start_page():
    return render_template('index.html')
@app.route('/login')
def login_page():

@app.route('/start')
def external_menu():
    if 'user_id' in session:
        print('Есть ф сессии')
        return render_template('external_user_menu.html')
    else:
        #make external API call
        login = 'pivovar'  # это заглушка
        password = 'pivovar'
        response = requests.get(
            f'http://127.0.0.1:5002/find-user',
            headers={'Authorization': create_basic_auth_token(login, password)}
        )
        print('response', response)
        resp_json = response.json()  #изфлекаем тело отфета
        print('resp_json',resp_json)
        if resp_json['status'] == 200:
            return save_in_session_and_redirect(resp_json['user'])
        else:
            return resp_json