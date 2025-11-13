/**
 * Sample JavaScript file for testing the parser.
 */

import React from 'react';
import { useState } from 'react';

class UserManager {
    constructor(name) {
        this.name = name;
        this.users = [];
    }

    addUser(user) {
        this.users.push(user);
    }

    async fetchUsers() {
        const response = await fetch('/api/users');
        return response.json();
    }
}

function processData(items) {
    return items.map(item => item * 2);
}

const calculateTotal = (numbers) => {
    return numbers.reduce((acc, num) => acc + num, 0);
};

async function handleSubmit(event) {
    event.preventDefault();
    const data = await fetchData();
    console.log(data);
}

export { UserManager, processData, calculateTotal };
export default handleSubmit;
