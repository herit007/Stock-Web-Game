// static/js/game.js

document.addEventListener('DOMContentLoaded', () => {
    fetchMarketData();
    document.getElementById('next-day-btn').addEventListener('click', advanceDay);
    document.getElementById('trade-form').addEventListener('submit', handleTrade);
});

// --- Core Data Fetching ---
function fetchMarketData() {
    fetch('/api/market_data')
        .then(response => response.json())
        .then(data => {
            updateUI(data);
        })
        .catch(error => console.error('Error fetching market data:', error));
}

// --- UI Rendering ---
function updateUI(data) {
    // 1. Update Day Counter
    document.getElementById('day-counter').textContent = `Day: ${data.day}`;
    
    // 2. Update Portfolio Summary
    document.getElementById('cash').textContent = data.portfolio.cash.toFixed(2);
    document.getElementById('net-worth').textContent = data.portfolio.net_worth.toFixed(2);
    
    const holdingsDiv = document.getElementById('holdings');
    holdingsDiv.innerHTML = '<h3>Holdings</h3>';
    if (data.portfolio.holdings.length === 0) {
        holdingsDiv.innerHTML += '<p>No stocks held.</p>';
    } else {
        const ul = document.createElement('ul');
        data.portfolio.holdings.forEach(item => {
            const li = document.createElement('li');
            li.innerHTML = `${item.symbol}: ${item.shares} shares @ $${item.price.toFixed(2)} (Value: $${item.value.toFixed(2)})`;
            ul.appendChild(li);
        });
        holdingsDiv.appendChild(ul);
    }
    
    // 3. Update Market Table
    const marketTableBody = document.querySelector('#market-table tbody');
    marketTableBody.innerHTML = ''; // Clear existing rows
    
    // Convert stocks object to an array for easy iteration
    const stockSymbols = Object.keys(data.stocks);
    
    stockSymbols.forEach(symbol => {
        const price = data.stocks[symbol];
        const row = marketTableBody.insertRow();
        row.insertCell().textContent = symbol;
        row.insertCell().textContent = `$${price.toFixed(2)}`;
        
        const actionCell = row.insertCell();
        const buyBtn = document.createElement('button');
        buyBtn.textContent = 'Buy';
        buyBtn.onclick = () => showTradeForm('buy', symbol, price);
        
        const sellBtn = document.createElement('button');
        sellBtn.textContent = 'Sell';
        sellBtn.onclick = () => showTradeForm('sell', symbol, price);

        actionCell.appendChild(buyBtn);
        actionCell.appendChild(sellBtn);
    });
}

// --- Interaction Handlers ---
let currentPrice = 0;

function showTradeForm(action, symbol, price) {
    const container = document.getElementById('trade-form-container');
    document.getElementById('trade-title').textContent = `${action.toUpperCase()} ${symbol}`;
    document.getElementById('trade-symbol').value = symbol;
    document.getElementById('trade-action').value = action;
    
    const amountInput = document.getElementById('trade-amount');
    amountInput.value = 1; // Reset to 1
    amountInput.oninput = updateCostDisplay; // Link to cost update
    currentPrice = price; // Store price globally for calculation
    
    updateCostDisplay();
    container.style.display = 'block';
}

function updateCostDisplay() {
    const amount = parseInt(document.getElementById('trade-amount').value) || 0;
    const cost = (amount * currentPrice).toFixed(2);
    document.getElementById('trade-cost').textContent = cost;
}

function handleTrade(event) {
    event.preventDefault();
    
    const symbol = document.getElementById('trade-symbol').value;
    const action = document.getElementById('trade-action').value;
    const amount = parseInt(document.getElementById('trade-amount').value);
    
    fetch('/api/trade', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
        },
        body: JSON.stringify({ symbol, action, amount })
    })
    .then(response => response.json())
    .then(data => {
        showMessage(data.message, data.status === 'success' ? 'green' : 'red');
        document.getElementById('trade-form-container').style.display = 'none';
        fetchMarketData(); // Refresh data after trade
    })
    .catch(error => {
        showMessage('An unexpected error occurred.', 'red');
        console.error('Trade error:', error);
    });
}

function advanceDay() {
    document.getElementById('next-day-btn').disabled = true;
    showMessage('Advancing market day...', 'orange');
    
    fetch('/api/next_day', { method: 'POST' })
        .then(response => response.json())
        .then(data => {
            showMessage(data.message, 'blue');
            document.getElementById('next-day-btn').disabled = false;
            fetchMarketData(); // Refresh data after day advance
        })
        .catch(error => {
            showMessage('Error advancing day.', 'red');
            document.getElementById('next-day-btn').disabled = false;
            console.error('Day advance error:', error);
        });
}

function showMessage(message, color) {
    const status = document.getElementById('status-message');
    status.textContent = message;
    status.style.color = color;
    setTimeout(() => { status.textContent = ''; }, 3000); // Clear message after 3 seconds
}