const pdfInput = document.getElementById('pdfInput');
const uploadLoader = document.getElementById('uploadLoader');
const messagesContainer = document.getElementById('messagesContainer');
const queryInput = document.getElementById('queryInput');
const sendBtn = document.getElementById('sendBtn');
const hitlPanel = document.getElementById('hitlPanel');
const hitlResponse = document.getElementById('hitlResponse');
const resolveHitlBtn = document.getElementById('resolveHitlBtn');

let currentThreadId = Math.random().toString(36).substring(2, 15);

async function refreshStats() {
    try {
        const res = await fetch('/api/v1/stats');
        if(res.ok) {
            const data = await res.json();
            document.getElementById('stat-docs').innerText = data.documents || 0;
            document.getElementById('stat-chunks').innerText = data.chunks || 0;
            document.getElementById('stat-embeddings').innerText = data.embeddings || 0;
        }
    } catch(e) {}
}

async function refreshDocuments() {
    try {
        const res = await fetch('/api/v1/documents');
        if (res.ok) {
            const data = await res.json();
            const list = document.getElementById('documentList');
            if (list) {
                list.innerHTML = '';
                if(data.documents.length === 0) {
                    list.innerHTML = '<li class="doc-item" style="justify-content:center;">No documents uploaded.</li>';
                } else {
                    data.documents.forEach(doc => {
                        list.innerHTML += `<li class="doc-item uploaded">
                            <div class="doc-name"><div class="indicator" style="width:6px; height:6px; background:#10b981; border-radius:50%; flex-shrink:0;"></div> <span style="overflow: hidden; text-overflow: ellipsis;">${doc}</span></div>
                            <button class="delete-btn" onclick="deleteDocument('${doc}')" title="Delete document">&times;</button>
                        </li>`;
                    });
                }
            }
        }
    } catch(e) {}
}

async function deleteDocument(filename) {
    if(!confirm(`Are you sure you want to permanently delete '${filename}' from the Knowledge Base?`)) return;
    try {
        const res = await fetch(`/api/v1/documents/${encodeURIComponent(filename)}`, { method: 'DELETE' });
        if(res.ok) {
            refreshDocuments();
            refreshStats();
            document.getElementById('messagesContainer').innerHTML += `<div class="message-wrapper system"><div class="avatar-small">🤖</div><div class="message">System: PDF <b>${filename}</b> has been deleted from the database.</div></div>`;
            document.getElementById('messagesContainer').scrollTop = document.getElementById('messagesContainer').scrollHeight;
        } else {
            alert("Failed to delete document.");
        }
    } catch(e) {
        alert("Connection error.");
    }
}

// Initial load
refreshStats();
refreshDocuments();

pdfInput.addEventListener('change', async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    uploadLoader.style.display = 'block';
    
    const formData = new FormData();
    formData.append("file", file);

    try {
        const res = await fetch('/api/v1/upload', { method: 'POST', body: formData });
        const data = await res.json().catch(() => ({}));
        
        if (res.ok) {
            if(data.status === "error") {
                addMessage(`System: PDF <b>${file.name}</b> has already been uploaded previously.`, 'system');
            } else {
                addMessage(`System: PDF <b>${file.name}</b> added to your Knowledge Base! The AI can now reference it alongside all other documents.`, 'system');
                refreshStats(); // Update metrics automatically
                refreshDocuments(); // Re-fetch the sidebar list
            }
        } else {
            addMessage(`Upload failed.`, 'system');
        }
    } catch (err) {
        addMessage(`Connection error.`, 'system');
    } finally {
        uploadLoader.style.display = 'none';
        pdfInput.value = ''; // Reset
    }
});

function addMessage(text, role, reasoningJSON = null) {
    const wrapper = document.createElement('div');
    wrapper.className = `message-wrapper ${role}`;
    
    const avatar = document.createElement('div');
    avatar.className = 'avatar-small';
    avatar.innerText = role === 'user' ? 'U' : '🤖';
    
    if (reasoningJSON && role === 'system') {
        const msgBox = document.createElement('div');
        msgBox.className = 'message-tabs-container';
        
        msgBox.innerHTML = `
            <div class="tab-headers">
                <button class="tab-btn active" data-tab="answer">Answer & Sources</button>
                <button class="tab-btn" data-tab="reasoning">🧠 AI Reasoning</button>
            </div>
            <div class="tab-content active" data-tab="answer">${text}</div>
            <div class="tab-content" data-tab="reasoning">
                <div class="reasoning-block">
                    <h5>Raw Prompt Sent to LLM</h5>
                    <pre>${reasoningJSON.prompt ? reasoningJSON.prompt.replace(/</g, "&lt;").replace(/>/g, "&gt;") : 'N/A'}</pre>
                    <h5>Retrieved Chunks (k=${reasoningJSON.chunks ? reasoningJSON.chunks.length : 0})</h5>
                    ${(reasoningJSON.chunks || []).map((c, i) => `<div class="chunk-box"><strong>#${i+1}:</strong> ${c.replace(/</g, "&lt;").replace(/>/g, "&gt;")}</div>`).join('')}
                </div>
            </div>
        `;
        
        const btns = msgBox.querySelectorAll('.tab-btn');
        const contents = msgBox.querySelectorAll('.tab-content');
        btns.forEach(btn => {
            btn.addEventListener('click', () => {
                btns.forEach(b => b.classList.remove('active'));
                contents.forEach(c => c.classList.remove('active'));
                btn.classList.add('active');
                msgBox.querySelector('.tab-content[data-tab="' + btn.dataset.tab + '"]').classList.add('active');
            });
        });
        
        wrapper.appendChild(avatar);
        wrapper.appendChild(msgBox);
    } else {
        const msg = document.createElement('div');
        msg.className = 'message';
        msg.innerHTML = text;
        wrapper.appendChild(avatar);
        wrapper.appendChild(msg);
    }
    
    messagesContainer.appendChild(wrapper);
    messagesContainer.scrollTop = messagesContainer.scrollHeight;
    return wrapper;
}

function setNodeState(nodeId, state) {
    document.querySelectorAll('.node').forEach(n => n.classList.remove('active'));
    if(nodeId) {
        const node = document.getElementById(nodeId);
        if(state && node) node.classList.add('active');
    }
}

async function sendMessage() {
    const text = queryInput.value.trim();
    if (!text) return;

    addMessage(text, 'user');
    queryInput.value = '';
    
    const typingWrapper = document.createElement('div');
    typingWrapper.className = 'message-wrapper system';
    typingWrapper.innerHTML = `<div class="avatar-small">🤖</div><div class="message"><div class="typing"><span></span><span></span><span></span></div></div>`;
    messagesContainer.appendChild(typingWrapper);
    messagesContainer.scrollTop = messagesContainer.scrollHeight;

    // Simulate input node receiving data
    setNodeState('node-input', true);
    
    // Shortly after, shift to processing node while we wait for backend API
    setTimeout(() => {
        setNodeState('node-process', true);
    }, 600);

    try {
        const res = await fetch('/api/v1/chat', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ query: text, thread_id: currentThreadId })
        });
        const data = await res.json();
        
        typingWrapper.remove();

        if (data.status === 'pending_hitl') {
            setNodeState('node-hitl', true);
            addMessage(`<i>[Workflow paused: Escalating to Human Support Queue...]</i>`, 'system');
            hitlPanel.classList.add('active');
        } else {
            // Signal output node
            setNodeState('node-output', true);
            addMessage(data.answer, 'system', data.reasoning);
            
            // clear highlights completely after output is finished reading
            setTimeout(() => setNodeState('', false), 3000);
        }
    } catch (err) {
        typingWrapper.remove();
        setNodeState('', false);
        addMessage(`Error connecting to AI Backend.`, 'system');
    }
}

sendBtn.addEventListener('click', sendMessage);
queryInput.addEventListener('keypress', (e) => { if (e.key === 'Enter') sendMessage(); });

resolveHitlBtn.addEventListener('click', async () => {
    const text = hitlResponse.value.trim();
    if(!text) return;
    resolveHitlBtn.disabled = true;
    resolveHitlBtn.innerText = 'Resuming...';
    
    try {
        const res = await fetch(`/api/v1/hitl/resolve/${currentThreadId}`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ human_response: text })
        });
        const data = await res.json();
        if(res.ok) {
            hitlPanel.classList.remove('active');
            hitlResponse.value = '';
            setNodeState('node-output', true);
            addMessage(data.final_answer, 'system');
            setTimeout(() => setNodeState('', false), 3000);
        }
    } catch (e) {
        alert(e);
    } finally {
        resolveHitlBtn.disabled = false;
        resolveHitlBtn.innerText = 'Inject & Resume Run';
    }
});

document.getElementById('clearBtn').addEventListener('click', () => {
    messagesContainer.innerHTML = `<div class="message-wrapper system"><div class="avatar-small">🤖</div><div class="message">Chat cleared. Your knowledge base and previous documents are still actively loaded. What would you like to ask?</div></div>`;
});
