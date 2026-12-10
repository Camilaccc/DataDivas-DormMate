const account = document.getElementById('demo-account');
const workspace = document.getElementById('workspace');
const settings = document.getElementById('settings-form');
const conversation = document.getElementById('peer');
const messageForm = document.getElementById('message-form');
const thread = document.getElementById('thread');
let studentId;

// Read data when called with just a URL. Send data when given a second argument.
async function request(url, data) {
    let response;
    if (data === undefined) {
        response = await fetch('/api/' + url);
    } else {
        response = await fetch('/api/' + url, {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(data)
        });
    }
    const result = await response.json();
    if (!response.ok) throw new Error(result.error);
    return result;
}

function showStatus(message) {
    const status = document.getElementById('status');
    status.textContent = message;
    status.hidden = !message;
}

async function loadDashboard() {
    const dashboard = await request('dashboard');
    const profile = dashboard.profile;
    studentId = profile.id;
    if (account) account.value = profile.id;
    document.getElementById('welcome').textContent = 'Welcome, ' + profile.name;

    for (const name of ['name', 'budget', 'sleep', 'cleanliness']) {
        settings.elements[name].value = profile[name];
    }
    workspace.hidden = false;
    showCards(dashboard.cards);
}

function showCards(students) {
    const potential = document.getElementById('potential');
    const matches = document.getElementById('matches');
    const previousMatch = conversation.value;
    potential.replaceChildren();
    matches.replaceChildren();
    conversation.replaceChildren(new Option('Choose a match', ''));

    for (const student of students) {
        const template = document.getElementById('card-template');
        const card = template.content.cloneNode(true);
        card.querySelector('.avatar').textContent = student.name[0].toUpperCase();
        card.querySelector('h3').textContent = student.name;
        card.querySelector('.preferences').textContent =
            `$${student.budget}/month · ${student.sleep} · Cleanliness ${student.cleanliness}/5`;
        card.querySelector('.assessment strong').textContent = student.label;
        card.querySelector('.assessment p').textContent = student.detail;
        const button = card.querySelector('button');

        if (student.matched) {
            conversation.add(new Option(student.name, student.id));
            button.textContent = 'Open chat';
            button.onclick = function () {
                conversation.value = student.id;
                openChat();
                conversation.focus();
            };
            matches.append(card);
        } else {
            button.textContent = student.sent ? 'Interest sent' : 'Express interest';
            button.disabled = student.sent;
            button.onclick = () => sendInterest(student.id, button);
            potential.append(card);
        }
    }

    conversation.value = previousMatch;
    if (conversation.selectedIndex < 0) conversation.selectedIndex = 0;
    if (!matches.childElementCount) matches.textContent = 'No mutual matches yet.';
    if (!potential.childElementCount) potential.textContent = 'No potential matches right now.';
}

async function sendInterest(id, button) {
    button.disabled = true;
    try {
        const result = await request('interest/' + id, {});
        await loadDashboard();
        showStatus(result.matched ? 'You have a mutual match!' : 'Interest sent.');
    } catch (error) {
        showStatus(error.message);
        button.disabled = false;
    }
}

account?.addEventListener("change", async function () {
    if (!account.value) return;
    workspace.hidden = true;
    account.disabled = true;
    conversation.selectedIndex = 0;
    messageForm.reset();
    openChat();
    try {
        await request('demo', {student: Number(account.value)});
        await loadDashboard();
        showStatus('');
    } catch (error) {
        showStatus(error.message);
    } finally {
        account.disabled = false;
    }
});

document.getElementById('refresh-matches').onclick = async function () {
    try {
        const dashboard = await request('dashboard');
        showCards(dashboard.cards);
        showStatus('Matches refreshed.');
    } catch (error) {
        showStatus(error.message);
    }
};

settings.onsubmit = async function (event) {
    event.preventDefault();
    try {
        await request('settings', {
            name: settings.elements.name.value,
            budget: Number(settings.elements.budget.value),
            sleep: settings.elements.sleep.value,
            cleanliness: Number(settings.elements.cleanliness.value)
        });
        await loadDashboard();
        showStatus('Settings saved.');
    } catch (error) {
        showStatus(error.message);
    }
};

function openChat() {
    thread.replaceChildren();
    messageForm.hidden = !conversation.value;
    readMessages();
}

async function readMessages() {
    const peer = conversation.value;
    const currentStudent = studentId;
    if (!peer || workspace.hidden) return;

    try {
        const messages = await request('messages/' + peer);
        if (conversation.value !== peer || studentId !== currentStudent || workspace.hidden) return;
        const lastMessage = messages[messages.length - 1];
        if (lastMessage && thread.lastChild?.dataset.id === String(lastMessage.id)) return;

        thread.replaceChildren();
        for (const message of messages) {
            const bubble = document.createElement('p');
            bubble.dataset.id = message.id;
            bubble.textContent = message.body;
            if (message.sender === studentId) {
                bubble.textContent = 'You: ' + message.body;
                bubble.classList.add('mine');
            }
            thread.append(bubble);
        }
        thread.scrollTop = thread.scrollHeight;
    } catch (error) {
        showStatus(error.message);
    }
}

messageForm.onsubmit = async function (event) {
    event.preventDefault();
    const input = messageForm.elements.body;
    const send = messageForm.querySelector('button');
    const body = input.value;
    send.disabled = true;
    try {
        await request('messages/' + conversation.value, {body: body});
        if (input.value === body) input.value = '';
        await readMessages();
    } catch (error) {
        showStatus(error.message);
    } finally {
        send.disabled = false;
    }
};

conversation.onchange = openChat;
setInterval(readMessages, 1500);
loadDashboard().catch(error => showStatus(error.message));
