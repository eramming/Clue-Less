FROM python:3.12

RUN pip install pipenv

WORKDIR /code

COPY Pipfile ./

RUN pipenv install --deploy --skip-lock

COPY . .

WORKDIR /code/backend

CMD ["pipenv", "run", "python", "-m", "main"]
