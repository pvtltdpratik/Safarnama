"""Travel Setu entry point.

    python app.py                      # development server on http://127.0.0.1:6001
    flask --app app init-db            # create / upgrade tables (and load sample data in development)
    flask --app app make-admin EMAIL   # give an account the administrator role

The application itself lives in the travelsetu/ package.
"""
from dotenv import load_dotenv

load_dotenv()

from travelsetu import create_app  # noqa: E402

app = create_app()

if __name__ == '__main__':
    import os
    port = int(os.getenv('PORT', '6001'))
    print(f'Travel Setu running on http://127.0.0.1:{port}')
    app.run(debug=app.config['ENV_NAME'] == 'development', port=port, use_reloader=False)
