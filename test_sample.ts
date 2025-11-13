/**
 * Sample TypeScript file for testing the parser.
 */

interface User {
    id: number;
    name: string;
    email: string;
}

class UserService {
    private users: User[] = [];

    constructor(private apiUrl: string) {}

    async getUsers(): Promise<User[]> {
        const response = await fetch(this.apiUrl);
        return response.json();
    }

    addUser(user: User): void {
        this.users.push(user);
    }

    findUserById(id: number): User | undefined {
        return this.users.find(u => u.id === id);
    }
}

function transformData<T>(data: T[], transformer: (item: T) => T): T[] {
    return data.map(transformer);
}

export { User, UserService, transformData };
