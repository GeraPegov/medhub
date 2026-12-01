async function send_code() {
    const email = document.getElementById("email").value;
    console.log(email)
    const response = await fetch("/auth/send-code", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({ email })}); 
    const data = await response.json()
    
}